"""
Python 报告生成器

读取 EWMA 计算结果和矛盾检测结果，用 Jinja2 渲染 dashboard.html.j2 模板，
生成最终的 HTML 可视化报告，输出到 report_output/ 目录。
"""

import json
import argparse
from datetime import datetime
from pathlib import Path
from typing import Any

from jinja2 import Environment, FileSystemLoader, select_autoescape

from sanitizer import Sanitizer, create_sanitizer


def load_ewma_results(ewma_path: str) -> dict[str, Any]:
    """加载 EWMA 分析结果"""
    with open(ewma_path, "r", encoding="utf-8") as f:
        return json.load(f)


def load_contradictions(contr_path: str) -> dict[str, Any]:
    """加载矛盾检测结果"""
    with open(contr_path, "r", encoding="utf-8") as f:
        return json.load(f)


def prepare_dashboard_data(
    ewma_results: dict[str, Any],
    contradictions: dict[str, Any],
    lang: str = "zh",
) -> dict[str, Any]:
    """
    准备看板数据（支持多医院）

    将 EWMA 结果和矛盾检测结果合并，生成看板所需的数据结构

    Args:
        ewma_results: EWMA 分析结果
        contradictions: 矛盾检测结果
        lang: 界面语言 ('zh' or 'en')
    """
    # i18n labels
    if lang == "en":
        labels = {
            "title": "Metric-Narrative Consistency Detection Dashboard",
            "generated_at": "Generated At",
            "ewma_lambda": "EWMA λ",
            "baseline_seasons": "Baseline Seasons",
            "monitoring_metrics": "Monitoring Metrics",
            "contradictions_detected": "Contradictions Detected",
            "metrics_with_contradictions": "Metrics with Contradictions",
            "contradiction_rate": "Contradiction Rate",
            "ewma_control_chart": "EWMA Control Chart",
            "contradiction_details": "Contradiction Details",
            "filter_all": "All",
            "search_placeholder": "Search metric name or narrative...",
            "metric_name": "Metric Name",
            "quarter": "Quarter",
            "current_value": "Current Value",
            "contradiction_type": "Contradiction Type",
            "severity": "Severity",
            "narrative_content": "Narrative Content",
            "numeric_evidence": "Numeric Evidence",
            "total_records": "Total Records",
            "print_export_pdf": "Print / Export PDF",
            "current_value_label": "Current Value",
            "ewma_label": "EWMA",
            "ucl_label": "UCL",
            "cl_label": "CL",
            "lcl_label": "LCL",
            "target": "Target",
            "normal": "Normal",
            "abnormal": "Abnormal",
            "anomaly_count": "anomalies",
            "no_data": "No Data",
            "rule": "Rule",
            "historical_comparison": "Historical Trend Comparison",
            "baseline_quarter": "Baseline Quarter",
            "compare_quarter": "Comparison Quarter",
            "diff_threshold": "Difference Threshold",
            "compare_btn": "Compare",
            "diff": "Diff",
        }
        hospital_default = "Default Hospital"
    else:
        labels = {
            "title": "指标叙述一致性检测看板",
            "generated_at": "生成时间",
            "ewma_lambda": "EWMA λ",
            "baseline_seasons": "基线季节数",
            "monitoring_metrics": "监测指标数",
            "contradictions_detected": "检测到矛盾数",
            "metrics_with_contradictions": "涉及矛盾指标数",
            "contradiction_rate": "矛盾比例",
            "ewma_control_chart": "EWMA 控制图",
            "contradiction_details": "矛盾检测详情",
            "filter_all": "全部",
            "search_placeholder": "搜索指标名称或叙述...",
            "metric_name": "指标名称",
            "quarter": "季度",
            "current_value": "当前值",
            "contradiction_type": "矛盾类型",
            "severity": "严重程度",
            "narrative_content": "叙述内容",
            "numeric_evidence": "数值证据",
            "total_records": "共",
            "print_export_pdf": "打印 / 导出 PDF",
            "current_value_label": "当前值",
            "ewma_label": "EWMA",
            "ucl_label": "UCL",
            "cl_label": "CL",
            "lcl_label": "LCL",
            "target": "目标",
            "normal": "正常",
            "abnormal": "异常",
            "anomaly_count": "条异常",
            "no_data": "无数据",
            "rule": "规则",
            "historical_comparison": "历史趋势对比",
            "baseline_quarter": "基线季度",
            "compare_quarter": "对比季度",
            "diff_threshold": "差异阈值",
            "compare_btn": "开始对比",
            "diff": "差异",
        }
        hospital_default = "默认医院"

    # 提取医院列表
    hospitals = ewma_results.get("hospitals", [{"hospital_id": "default", "hospital_name": hospital_default}])

    # 构建矛盾索引：(hospital_id, metric_id, season) -> contradiction list
    contr_index: dict[tuple, list] = {}
    for contr in contradictions.get("contradictions", []):
        key = (contr.get("hospital_id", "default"), contr["metric_id"], contr["season"])
        if key not in contr_index:
            contr_index[key] = []
        contr_index[key].append(contr)

    # 建立 metric_id -> 指标名称 映射
    metric_name_map: dict[str, str] = {}
    for mr in ewma_results.get("metric_results", []):
        metric_name_map[mr["metric_id"]] = mr["metric_name"]

    # 处理每个指标的数据
    metrics_data = []
    for mr in ewma_results.get("metric_results", []):
        hospital_id = mr.get("hospital_id", "default")
        metric_info = {
            "metric_id": mr["metric_id"],
            "metric_name": mr["metric_name"],
            "hospital_id": hospital_id,
            "hospital_name": mr.get("hospital_name", hospital_default),
            "unit": mr["unit"],
            "target": mr["target"],
            "baseline": mr["baseline"],
            "current_values": [],
        }

        for cv in mr["current_values"]:
            key = (hospital_id, mr["metric_id"], cv["season"])
            metric_contrs = contr_index.get(key, [])

            # 准备图表数据
            chart_data = {
                "season": cv["season"],
                "value": cv["value"],
                "ewma_value": cv["ewma_value"],
                "ucl": cv["ucl"],
                "lcl": cv["lcl"],
                "cl": cv["cl"],
                "is_within_bounds": cv["is_within_bounds"],
                "has_contradiction": len(metric_contrs) > 0,
                "contradictions": metric_contrs,
            }
            metric_info["current_values"].append(chart_data)

        metrics_data.append(metric_info)

    # 所有矛盾清单（跨所有季节，不限于 EWMA current_values）
    all_contr_list = []
    for contr in contradictions.get("contradictions", []):
        all_contr_list.append({
            "metric_id": contr["metric_id"],
            "metric_name": metric_name_map.get(contr["metric_id"], contr["metric_name"]),
            "hospital_id": contr.get("hospital_id", "default"),
            "hospital_name": contr.get("hospital_name", hospital_default),
            "season": contr["season"],
            "current_value": contr["current_value"],
            "rule": contr["rule"],
            "description": contr["description"],
            "narrative_excerpt": contr.get("narrative_excerpt", ""),
            "evidence": contr.get("evidence", {}),
            "severity_score": contr.get("severity_score", 2),
        })

    # 按 metric_id 分组，用于在模板中渲染
    contr_by_metric: dict[str, list] = {}
    for c in all_contr_list:
        mid = c["metric_id"]
        if mid not in contr_by_metric:
            contr_by_metric[mid] = []
        contr_by_metric[mid].append(c)

    # 按 hospital_id 分组矛盾数，用于 tab badge
    contr_count_by_hospital: dict[str, int] = {}
    for c in all_contr_list:
        hid = c.get("hospital_id", "default")
        contr_count_by_hospital[hid] = contr_count_by_hospital.get(hid, 0) + 1

    # 涉及矛盾的指标ID集合
    metrics_with_contr_ids = set(contr_by_metric.keys())

    return {
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "lambda": ewma_results.get("lambda", 0.3),
        "baseline_seasons": ewma_results.get("baseline_seasons", 6),
        "hospitals": hospitals,
        "metrics": metrics_data,
        "all_contradictions": all_contr_list,
        "contradictions_by_metric": contr_by_metric,
        "contr_count_by_hospital": contr_count_by_hospital,
        "summary": {
            "total_metrics": len(metrics_data),
            "total_contradictions": contradictions.get("total_contradictions", 0),
            "metrics_with_contr": len(metrics_with_contr_ids),
        },
        "labels": labels,
        "lang": lang,
    }


def generate_report(
    dashboard_data: dict[str, Any],
    template_path: str,
    output_path: str,
) -> None:
    """
    使用 Jinja2 渲染 HTML 报告

    Args:
        dashboard_data: 看板数据
        template_path: 模板文件路径
        output_path: 输出 HTML 文件路径
    """
    template_dir = Path(template_path).parent
    template_name = Path(template_path).name

    env = Environment(
        loader=FileSystemLoader(str(template_dir)),
        autoescape=select_autoescape(["html", "xml"]),
    )

    template = env.get_template(template_name)
    html_content = template.render(**dashboard_data)

    output_file = Path(output_path)
    output_file.parent.mkdir(parents=True, exist_ok=True)

    with open(output_file, "w", encoding="utf-8") as f:
        f.write(html_content)

    print(f"HTML 报告已生成: {output_file}")


def main():
    parser = argparse.ArgumentParser(description="生成 HTML 可视化报告")
    parser.add_argument("--ewma-results", type=str, default="data/ewma_results.json", help="EWMA 分析结果")
    parser.add_argument("--contradictions", type=str, default="data/contradictions.json", help="矛盾检测结果")
    parser.add_argument("--template", type=str, default="templates/dashboard.html.j2", help="HTML 模板路径")
    parser.add_argument("--output-dir", type=str, default="report_output", help="输出目录")
    parser.add_argument("--sanitize", action="store_true", help="启用敏感信息脱敏（将医院名称等替换为 [脱敏]）")
    parser.add_argument("--sanitize-config", type=str, default=None, help="脱敏配置文件路径（JSON）")
    parser.add_argument("--sanitize-replacement", type=str, default="[脱敏]", help="脱敏替换标签（默认 [脱敏]）")
    parser.add_argument("--lang", type=str, default="zh", choices=["zh", "en"], help="界面语言（默认 zh）")
    args = parser.parse_args()

    # 加载数据
    ewma_results = load_ewma_results(args.ewma_results)
    contradictions = load_contradictions(args.contradictions)

    # 准备看板数据
    dashboard_data = prepare_dashboard_data(ewma_results, contradictions, lang=args.lang)

    # 敏感信息脱敏
    if args.sanitize:
        sanitizer = create_sanitizer(
            config_path=args.sanitize_config,
            replacement=args.sanitize_replacement,
        )
        dashboard_data = sanitizer.sanitize_dashboard_data(dashboard_data)
        if args.lang == "en":
            print(f"Sanitization enabled (replacement: {args.sanitize_replacement})")
        else:
            print(f"敏感信息脱敏已启用（替换标签: {args.sanitize_replacement}）")

    # 生成报告
    timestamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    output_path = Path(args.output_dir) / f"metric-report-{timestamp}.html"

    generate_report(dashboard_data, args.template, str(output_path))

    # i18n messages for summary
    if args.lang == "en":
        print(f"\nHTML report generated: {output_path}")
        print("\nReport Summary:")
        print(f"  Metrics: {dashboard_data['summary']['total_metrics']}")
        print(f"  Contradictions Detected: {dashboard_data['summary']['total_contradictions']}")
        print(f"  Metrics with Contradictions: {dashboard_data['summary']['metrics_with_contr']}")
    else:
        print(f"\nHTML 报告已生成: {output_path}")
        print("\n报告摘要:")
        print(f"  指标数: {dashboard_data['summary']['total_metrics']}")
        print(f"  检测到矛盾数: {dashboard_data['summary']['total_contradictions']}")
        print(f"  涉及矛盾的指标数: {dashboard_data['summary']['metrics_with_contr']}")


if __name__ == "__main__":
    main()
