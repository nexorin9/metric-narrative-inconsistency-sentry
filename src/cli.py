"""
Python CLI 入口

调用各模块，输出彩色告警报告。
报告显示：可疑指标列表（按严重程度排序）、矛盾详情（矛盾类型+数值证据+文本证据）、EWMA 基线状态摘要。
"""

import json
import sys
import argparse
from pathlib import Path
from typing import Any, Optional

try:
    from colorama import init, Fore, Back, Style

    init(autoreset=True)
    HAS_COLORAMA = True
except ImportError:
    HAS_COLORAMA = False
    # Fallback - no colors
    class Fore:
        RED = GREEN = YELLOW = BLUE = MAGENTA = CYAN = WHITE = RESET = ""
    class Back:
        BLACK = RED = GREEN = YELLOW = BLUE = MAGENTA = CYAN = WHITE = RESET = ""
    class Style:
        BRIGHT = RESET_ALL = ""

from src.data_simulator import generate_metric_data, generate_narrative_data, generate_metric_stream, get_metrics
from src.ewma_engine import process_metrics, EWMAStateTracker
from src.contradiction_engine import process_contradictions, CONTRADICTION_DESCRIPTIONS, ContradictionStateTracker
from src.validators import validate_metric_data, validate_narrative_data, format_validation_report
from src.sanitizer import Sanitizer, create_sanitizer
from src.api_server import app as api_app
from src.logger import init_logger, get_logger
from src.webhook import push_webhook_if_enabled
from src.subscriptions import (
    load_subscription_rules,
    filter_contradictions_by_subscription,
    send_subscription_alerts,
)
import uvicorn


# 严重程度评分映射
SEVERITY_SCORES = {
    1: 5,  # ZERO_VS_HISTORY - 最严重
    2: 4,  # DIRECTION_MISMATCH
    3: 4,  # STABLE_VS_CHANGE
    4: 3,  # STABLE_VS_VARIANCE
    5: 2,  # NORMAL_VS_ALERT - 最轻微
}


def get_severity_score(rule: int) -> int:
    """获取矛盾规则的严重程度评分"""
    return SEVERITY_SCORES.get(rule, 2)


def colored(text: str, color: str) -> str:
    """为文本添加颜色"""
    if not HAS_COLORAMA:
        return text
    return f"{color}{text}{Style.RESET_ALL}"


def red(text: str) -> str:
    return colored(text, Fore.RED)


def yellow(text: str) -> str:
    return colored(text, Fore.YELLOW)


def green(text: str) -> str:
    return colored(text, Fore.GREEN)


def blue(text: str) -> str:
    return colored(text, Fore.CYAN)


def magenta(text: str) -> str:
    return colored(text, Fore.MAGENTA)


def cyan(text: str) -> str:
    return colored(text, Fore.CYAN)


def bright(text: str) -> str:
    if not HAS_COLORAMA:
        return text
    return f"{Style.BRIGHT}{text}{Style.RESET_ALL}"


def print_header(title: str) -> None:
    """打印标题"""
    print()
    print(bright("=" * 60))
    print(bright(f"  {title}"))
    print(bright("=" * 60))


def print_subheader(title: str) -> None:
    """打印子标题"""
    print()
    print(blue(f"── {title} ──"))


def analyze(
    data_dir: str = "data",
    lambda_: float = 0.3,
    baseline_seasons: int = 6,
    output_json: bool = False,
    rules_config: Optional[str] = None,
    verbose: bool = False,
    sanitize: bool = False,
    sanitize_config: Optional[str] = None,
    sanitize_replacement: str = "[脱敏]",
    webhook_url: Optional[str] = None,
    webhook_retry: int = 3,
    webhook_lang: str = "zh",
    subscribe_config: Optional[str] = None,
    smtp_host: Optional[str] = None,
    smtp_port: int = 587,
    smtp_user: Optional[str] = None,
    smtp_password: Optional[str] = None,
    from_email: Optional[str] = None,
    to_emails: Optional[list[str]] = None,
    subscribe_retry: int = 3,
    subscribe_lang: str = "zh",
) -> dict[str, Any]:
    """
    运行完整分析流程

    Args:
        data_dir: 数据目录
        lambda_: EWMA 平滑系数
        baseline_seasons: 基线季度数
        output_json: 是否输出 JSON
        rules_config: 规则配置文件路径（YAML）
        verbose: 是否输出详细日志
        sanitize: 是否启用敏感信息脱敏
        sanitize_config: 脱敏配置文件路径
        sanitize_replacement: 脱敏替换标签
        webhook_url: Webhook URL（支持企业微信/钉钉机器人）
        webhook_retry: Webhook 重试次数
        webhook_lang: Webhook 消息语言
        subscribe_config: 订阅配置文件路径（YAML）
        smtp_host: SMTP 服务器地址
        smtp_port: SMTP 端口
        smtp_user: SMTP 用户名
        smtp_password: SMTP 密码
        from_email: 发件人邮箱
        to_emails: 收件人邮箱列表
        subscribe_retry: 邮件发送重试次数
        subscribe_lang: 邮件语言

    Returns:
        分析结果
    """
    # 初始化日志
    logger = init_logger(verbose=verbose)
    logger.info("开始分析流程", extra={"data_dir": data_dir, "lambda": lambda_, "baseline_seasons": baseline_seasons})

    data_path = Path(data_dir)

    # 生成模拟数据（如果不存在）
    metric_data_path = data_path / "metric_data.json"
    narrative_data_path = data_path / "narrative_data.json"

    if not metric_data_path.exists():
        print(yellow("生成模拟数据..."))
        logger.info("生成模拟指标数据")
        metric_data = generate_metric_data(seasons=8, contradiction_rate=0.3)
        with open(metric_data_path, "w", encoding="utf-8") as f:
            json.dump(metric_data, f, ensure_ascii=False, indent=2)
        logger.info(f"指标数据已生成: {metric_data_path}")

    if not narrative_data_path.exists():
        print(yellow("生成叙述数据..."))
        logger.info("生成模拟叙述数据")
        with open(metric_data_path, "r", encoding="utf-8") as f:
            metric_data = json.load(f)
        narrative_data = generate_narrative_data(metric_data, contradiction_rate=0.3)
        with open(narrative_data_path, "w", encoding="utf-8") as f:
            json.dump(narrative_data, f, ensure_ascii=False, indent=2)
        logger.info(f"叙述数据已生成: {narrative_data_path}")

    # 加载数据
    logger.info("加载数据文件")
    with open(metric_data_path, "r", encoding="utf-8") as f:
        metric_data = json.load(f)
    with open(narrative_data_path, "r", encoding="utf-8") as f:
        narrative_data = json.load(f)
    logger.info(f"数据加载完成: {len(metric_data.get('metrics', []))} 条指标记录, {len(narrative_data.get('narratives', []))} 条叙述记录")

    # 敏感信息脱敏
    if sanitize:
        sanitizer = create_sanitizer(
            config_path=sanitize_config,
            replacement=sanitize_replacement,
        )
        metric_data = sanitizer.sanitize_metric_data(metric_data)
        narrative_data = sanitizer.sanitize_narrative_data(narrative_data)
        print(f"敏感信息脱敏已启用（替换标签: {sanitize_replacement}）")
        logger.info(f"敏感信息脱敏已完成")

    # 数据校验
    print(yellow("校验数据..."))
    logger.info("开始数据校验")
    metric_validation = validate_metric_data(metric_data)
    narrative_validation = validate_narrative_data(narrative_data)

    if not metric_validation.valid:
        logger.error(f"指标数据校验失败: {len(metric_validation.errors)} 个错误")
        print(red("指标数据校验失败:"))
        for err in metric_validation.errors:
            print(f"   {err}")
        for warn in metric_validation.warnings:
            print(yellow(f"   警告: {warn}"))
        print(red("\n请修复指标数据错误后重试。"))
        return {"ewma_results": {}, "contradictions": {"contradictions": [], "total_contradictions": 0}}

    if not narrative_validation.valid:
        logger.error(f"叙述数据校验失败: {len(narrative_validation.errors)} 个错误")
        print(red("叙述数据校验失败:"))
        for err in narrative_validation.errors:
            print(f"   {err}")
        for warn in narrative_validation.warnings:
            print(yellow(f"   警告: {warn}"))
        print(red("\n请修复叙述数据错误后重试。"))
        return {"ewma_results": {}, "contradictions": {"contradictions": [], "total_contradictions": 0}}

    # 显示警告（不影响运行）
    if metric_validation.warnings:
        for warn in metric_validation.warnings:
            print(yellow(f"   指标数据警告: {warn}"))
    if narrative_validation.warnings:
        for warn in narrative_validation.warnings:
            print(yellow(f"   叙述数据警告: {warn}"))
    logger.info("数据校验通过")

    # EWMA 分析
    print(yellow("运行 EWMA 控制图分析..."))
    logger.info("开始 EWMA 控制图分析", extra={"lambda": lambda_, "baseline_seasons": baseline_seasons})
    ewma_results = process_metrics(metric_data, lambda_=lambda_, baseline_seasons=baseline_seasons)
    ewma_metrics_count = len(ewma_results.get("metric_results", []))
    ewma_within_count = sum(
        sum(1 for cv in mr["current_values"] if cv.get("is_within_bounds", True))
        for mr in ewma_results.get("metric_results", [])
    )
    ewma_total_count = sum(len(mr["current_values"]) for mr in ewma_results.get("metric_results", []))
    logger.info(f"EWMA 分析完成: {ewma_metrics_count} 个指标, 基线内 {ewma_within_count}/{ewma_total_count}")

    # 矛盾检测
    print(yellow("运行矛盾检测..."))
    logger.info("开始矛盾检测", extra={"rules_config": rules_config})
    contradictions = process_contradictions(ewma_results, narrative_data, metric_data, rules_config)
    total_contr = contradictions.get("total_contradictions", 0)
    logger.info(f"矛盾检测完成: 检测到 {total_contr} 个矛盾")

    # 为矛盾添加严重程度评分
    for contr in contradictions.get("contradictions", []):
        contr["severity_score"] = get_severity_score(contr.get("rule", 5))

    # 按严重程度排序
    contradictions["contradictions"] = sorted(
        contradictions.get("contradictions", []),
        key=lambda x: x.get("severity_score", 0),
        reverse=True,
    )

    logger.info("分析流程完成", extra={"total_contradictions": total_contr})

    # Webhook 告警推送
    if webhook_url:
        logger.info(f"推送 Webhook 告警到 {webhook_url}")
        push_webhook_if_enabled(
            url=webhook_url,
            ewma_results=ewma_results,
            contradictions=contradictions,
            retry=webhook_retry,
            lang=webhook_lang,
            logger=logger,
        )

    # 告警订阅邮件发送
    if subscribe_config and smtp_host and from_email and to_emails:
        logger.info(f"发送订阅告警邮件到 {to_emails}")
        subscription_rules = load_subscription_rules(subscribe_config)
        if subscription_rules:
            success, msg = send_subscription_alerts(
                smtp_host=smtp_host,
                smtp_port=smtp_port,
                smtp_user=smtp_user,
                smtp_password=smtp_password,
                from_email=from_email,
                to_emails=to_emails,
                ewma_results=ewma_results,
                contradictions=contradictions,
                subscription_rules=subscription_rules,
                retry=subscribe_retry,
                lang=subscribe_lang,
                logger=logger,
            )
            if success:
                print(green(f"订阅告警邮件发送成功: {msg}"))
            else:
                print(yellow(f"订阅告警邮件发送失败: {msg}"))
        else:
            print(yellow("订阅配置为空或无可用规则，跳过邮件发送"))

    return {
        "ewma_results": ewma_results,
        "contradictions": contradictions,
    }


def print_analysis_report(results: dict[str, Any], output_json: bool = False, lang: str = "zh") -> None:
    """打印彩色告警报告"""
    ewma_results = results["ewma_results"]
    contradictions = results["contradictions"]

    # i18n strings
    if lang == "en":
        title = "Metric-Narrative Consistency SPC Detection Report"
        ewma_summary = "EWMA Baseline Status Summary"
        baseline_within = "Within" if lang == "en" else "基线内"
        contradiction_summary = "Contradiction Detection Summary"
        no_contr = "No contradictions detected"
        contr_found = "contradictions detected"
        type_dist = "Type Distribution"
        high = "High"
        medium = "Medium"
        low = "Low"
        suspicious = "Suspicious Metrics (sorted by severity)"
        more = "more contradictions"
        overall = "Overall Statistics"
        metric_total = "Total Metrics"
        contr_metrics = "Metrics with Contradictions"
        json_output = "JSON Output"
    else:
        title = "上报指标「数字正常叙述异常」SPC 检测报告"
        ewma_summary = "EWMA 基线状态摘要"
        baseline_within = "基线内"
        contradiction_summary = "矛盾检测摘要"
        no_contr = "未检测到矛盾"
        contr_found = "检测到矛盾"
        type_dist = "矛盾类型分布"
        high = "高"
        medium = "中"
        low = "低"
        suspicious = "可疑指标列表（按严重程度排序）"
        more = "条矛盾"
        overall = "整体统计"
        metric_total = "指标总数"
        contr_metrics = "涉及矛盾的指标-季度组合"
        json_output = "JSON 输出"

    print_header(title)

    # EWMA 摘要
    print_subheader(ewma_summary)
    for mr in ewma_results.get("metric_results", []):
        metric_name = mr["metric_name"]
        baseline = mr["baseline"]
        within_count = sum(
            1 for cv in mr["current_values"]
            if cv.get("is_within_bounds", True)
        )
        total_count = len(mr["current_values"])

        status = green(f"✓ {baseline_within}") if within_count == total_count else yellow(f"⚠ {within_count}/{total_count}")
        print(f"  {metric_name}: {status}")
        print(f"    UCL={baseline['ucl']:.4f}, CL={baseline['cl']:.4f}, LCL={baseline['lcl']:.4f}")

    # 矛盾摘要
    print_subheader(contradiction_summary)
    total_contr = contradictions.get("total_contradictions", 0)
    if total_contr == 0:
        print(green(f"  ✓ {no_contr}"))
    else:
        print(red(f"  ⚠ {contr_found} {total_contr}"))

        # 按类型统计
        by_type: dict[int, int] = {}
        for contr in contradictions.get("contradictions", []):
            rule = contr["rule"]
            by_type[rule] = by_type.get(rule, 0) + 1

        print(f"\n  {type_dist}:")
        for rule, count in sorted(by_type.items(), key=lambda x: -x[1]):
            desc = CONTRADICTION_DESCRIPTIONS.get(rule, "未知")
            severity = get_severity_score(rule)
            severity_label = red(high) if severity >= 4 else yellow(medium) if severity >= 3 else green(low)
            rule_label = "Rule" if lang == "en" else "规则"
            print(f"    {rule_label}{int(rule)} ({desc}): {count} {severity_label}")

    # 可疑指标列表
    if contradictions.get("contradictions"):
        print_subheader(suspicious)
        for idx, contr in enumerate(contradictions.get("contradictions", [])[:10], 1):
            severity = contr.get("severity_score", 0)
            severity_color = red if severity >= 4 else yellow if severity >= 3 else cyan

            contr_type = "Contradiction Type" if lang == "en" else "矛盾类型"
            severity_lbl = "Severity" if lang == "en" else "严重程度"
            current_val = "Current" if lang == "en" else "当前值"
            num_evidence = "Numeric Evidence" if lang == "en" else "数值证据"
            text_evidence = "Text Evidence" if lang == "en" else "文本证据"

            print(f"\n  {idx}. {bright(contr['metric_name'])} @ {contr['season']}")
            print(f"     {contr_type}: {severity_color(CONTRADICTION_DESCRIPTIONS.get(contr['rule'], '未知'))}")
            print(f"     {severity_lbl}: {severity_color(str(severity) + '/5')}")
            print(f"     {current_val}: {contr.get('current_value', 'N/A')}")
            print(f"     {num_evidence}: {json.dumps(contr.get('evidence', {}), ensure_ascii=False)[:80]}...")
            print(f"     {text_evidence}: {contr.get('narrative_excerpt', '')[:60]}...")

        if len(contradictions.get("contradictions", [])) > 10:
            print(f"\n  ... {lang == 'en' and 'more' or '还有'} {len(contradictions['contradictions']) - 10} {more}")

    # 整体统计
    print_subheader(overall)
    total_metrics = len(ewma_results.get("metric_results", []))
    metrics_with_contr = len(set(
        (c["metric_id"], c["season"])
        for c in contradictions.get("contradictions", [])
    ))
    print(f"  {metric_total}: {total_metrics}")
    print(f"  {contr_metrics}: {metrics_with_contr}")

    if output_json:
        print("\n" + "=" * 60)
        print(f"{json_output}:")
        print(json.dumps(results, ensure_ascii=False, indent=2))


def replay(
    seasons: int = 8,
    lambda_: float = 0.3,
    baseline_seasons: int = 6,
    contradiction_rate: float = 0.3,
    interval: float = 0.5,
    config_path: str | None = None,
    lang: str = "zh",
) -> None:
    """
    回放模式：按时间线逐条处理数据，实时输出告警

    Args:
        seasons: 季度数
        lambda_: EWMA 平滑系数
        baseline_seasons: 基线季度数
        contradiction_rate: 矛盾植入比例
        interval: 输出间隔（秒）
        config_path: 指标配置文件路径
        lang: 界面语言
    """
    # i18n strings
    if lang == "en":
        title = "Metric-Narrative Consistency SPC Replay Mode"
        params = f"EWMA λ={lambda_}, Baseline={baseline_seasons}, Contradiction Rate={contradiction_rate*100:.0f}%"
        output_interval = f"Output Interval={interval}s"
        stop_hint = "Press Ctrl+C to stop replay"
        within_baseline = "Within"
        value_label = "Value"
        ewma_label = "EWMA"
        alert_label = "Alert"
        text_label = "Text"
        summary = f"Summary (processed {total_records} records)"
        cumulative_contr = "Cumulative Contradictions"
        stopped = "Replay Stopped"
        total_records_label = "Total Records"
        contr_detected = "Contradictions Detected"
        severe = "Severe"
        higher = "Higher"
        general = "General"
    else:
        title = "上报指标「数字正常叙述异常」SPC 回放模式"
        params = f"EWMA λ={lambda_}, 基线季度数={baseline_seasons}, 矛盾率={contradiction_rate*100:.0f}%"
        output_interval = f"输出间隔={interval}秒"
        stop_hint = "按 Ctrl+C 停止回放"
        within_baseline = "基线内"
        value_label = "数值"
        ewma_label = "EWMA"
        alert_label = "矛盾告警"
        text_label = "文本"
        summary = f"统计摘要 (已处理 {total_records} 条记录)"
        cumulative_contr = "累计矛盾"
        stopped = "回放已停止"
        total_records_label = "共处理记录"
        contr_detected = "检测到矛盾"
        severe = "严重"
        higher = "较高"
        general = "一般"

    # 加载指标配置
    metrics = get_metrics(config_path)

    # 初始化状态追踪器
    ewma_tracker = EWMAStateTracker(lambda_=lambda_)
    contradiction_tracker = ContradictionStateTracker()

    print_header(title)
    print(f"  {params}")
    print(f"  {output_interval}")
    print(yellow(f"\n  {stop_hint}"))
    print("-" * 60)

    total_records = 0
    total_contradictions = 0

    try:
        for item in generate_metric_stream(
            seasons=seasons,
            contradiction_rate=contradiction_rate,
            metrics=metrics,
            num_hospitals=1,
            interval=interval,
        ):
            metric = item["metric"]
            narrative = item["narrative"]

            # 获取或创建基线（使用前 baseline_seasons 条数据建立基线）
            metric_id = metric["metric_id"]
            hospital_id = metric["hospital_id"]

            state = ewma_tracker.get_state(metric_id, hospital_id)
            if state is None or len(state["history_values"]) < baseline_seasons:
                # 基线还未建立，先收集数据
                # 创建一个初始基线（基于历史值的简单统计）
                if state is None:
                    baseline = {
                        "ucl": metric["target"] + 3 * abs(metric["target"] * 0.3),
                        "lcl": metric["target"] - 3 * abs(metric["target"] * 0.3),
                        "cl": metric["target"],
                    }
                else:
                    # 使用已有历史值建立基线
                    import statistics
                    hist = state["history_values"]
                    mean = statistics.mean(hist)
                    stdev = statistics.stdev(hist) if len(hist) > 1 else 0
                    baseline = {
                        "ucl": mean + 3 * stdev,
                        "lcl": mean - 3 * stdev,
                        "cl": mean,
                    }
                ewma_result = ewma_tracker.update(
                    metric_id=metric_id,
                    hospital_id=hospital_id,
                    metric_name=metric["metric_name"],
                    current_value=metric["value"],
                    baseline=baseline,
                    unit=metric["unit"],
                    hospital_name=metric["hospital_name"],
                )
            else:
                # 使用现有基线进行增量更新
                ewma_result = ewma_tracker.update(
                    metric_id=metric_id,
                    hospital_id=hospital_id,
                    metric_name=metric["metric_name"],
                    current_value=metric["value"],
                    baseline=state["baseline"],
                    unit=metric["unit"],
                    hospital_name=metric["hospital_name"],
                )

            # 检测矛盾
            new_contradictions = contradiction_tracker.update(
                metric_id=metric_id,
                metric_name=metric["metric_name"],
                hospital_id=hospital_id,
                hospital_name=metric["hospital_name"],
                season=metric["season"],
                current_value=metric["value"],
                narrative=narrative,
                ewma_result=ewma_result,
            )

            total_records += 1

            # 输出当前记录信息
            within_status = green("✓") if ewma_result["is_within_bounds"] else red("✗")
            print(f"\n[{total_records}] {metric['hospital_name']} | {metric['season']} | {metric['metric_name']}")
            print(f"     {value_label}: {metric['value']}{metric['unit']} | {ewma_label}: {ewma_result['ewma_value']:.4f} | {within_status}{within_baseline}")

            # 如果检测到矛盾，输出告警
            if new_contradictions:
                for contr in new_contradictions:
                    total_contradictions += 1
                    severity = contr.get("severity_score", 0)
                    severity_label = red(severe) if severity >= 4 else yellow(higher) if severity >= 3 else cyan(general)
                    rule_desc = CONTRADICTION_DESCRIPTIONS.get(contr.get("rule", 5), "未知")
                    print(f"     {red('⚠ ' + alert_label)} [{severity_label}] {rule_desc}")
                    print(f"       {text_label}: {narrative[:50]}...")

            # 定期输出统计摘要
            if total_records % 10 == 0:
                print()
                print(yellow(f"  --- {summary} ---"))
                print(f"  {cumulative_contr}: {red(total_contradictions)}")
                print()

    except KeyboardInterrupt:
        print()
        print_header(stopped)
        print(f"  {total_records_label}: {total_records}")
        print(f"  {contr_detected}: {red(total_contradictions)}")


EPILOG_EXAMPLES = """
使用示例:
  # 生成模拟数据并运行分析（默认参数）
  python -m src.cli analyze --data-dir=data

  # 分析时指定 EWMA 参数，输出 JSON
  python -m src.cli analyze --lambda=0.2 --baseline-seasons=4 --output-json

  # 只显示高严重程度的矛盾（阈值4-5）
  python -m src.cli analyze --severity-threshold=4

  # 使用自定义规则配置文件
  python -m src.cli analyze --rules-config=data/contradiction_rules.yaml

  # 生成 HTML 报告
  python -m src.cli report --data-dir=data --output-dir=report_output

  # 使用自定义 HTML 模板生成报告
  python -m src.cli report --template=templates/dashboard.html.j2 --output-dir=report_output

  # 启动回放模式，实时监控数据流
  python -m src.cli replay --seasons=8 --interval=0.5
"""


def main():
    parser = argparse.ArgumentParser(
        description="上报指标「数字正常叙述异常」SPC 检测 CLI",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=EPILOG_EXAMPLES,
    )

    subparsers = parser.add_subparsers(dest="command", help="子命令")

    # analyze 子命令
    analyze_parser = subparsers.add_parser(
        "analyze",
        help="运行指标分析和矛盾检测",
        description="加载指标数据和叙述文本，运行 EWMA 控制图分析和矛盾检测规则，输出彩色告警报告。",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
使用示例:
  # 基本分析
  python -m src.cli analyze --data-dir=data

  # 指定 EWMA 参数
  python -m src.cli analyze --lambda=0.2 --baseline-seasons=4

  # 只显示高严重矛盾
  python -m src.cli analyze --severity-threshold=4

  # 输出 JSON 格式
  python -m src.cli analyze --output-json

  # 使用自定义规则配置
  python -m src.cli analyze --rules-config=data/contradiction_rules.yaml
        """,
    )
    analyze_parser.add_argument(
        "--data-dir",
        type=str,
        default="data",
        help="指标数据和叙述数据的目录（默认: data）",
    )
    analyze_parser.add_argument(
        "--lambda",
        type=float,
        default=0.3,
        dest="lambda_",
        help="EWMA 平滑系数，范围 0.1-0.5，越小对历史越敏感（默认: 0.3）",
    )
    analyze_parser.add_argument(
        "--baseline-seasons",
        type=int,
        default=6,
        help="用于训练基线的历史季度数（默认: 6）",
    )
    analyze_parser.add_argument(
        "--severity-threshold",
        type=int,
        default=1,
        choices=[1, 2, 3, 4, 5],
        help="只显示严重程度 >= 此阈值的矛盾（1-5，默认: 1 显示全部）",
    )
    analyze_parser.add_argument(
        "--output-json",
        action="store_true",
        help="在终端输出完整 JSON 格式结果",
    )
    analyze_parser.add_argument(
        "--rules-config",
        type=str,
        default=None,
        help="矛盾检测规则配置文件路径（YAML 格式，默认使用内置规则）",
    )
    analyze_parser.add_argument(
        "--verbose",
        "-v",
        action="store_true",
        help="输出详细日志（DEBUG 级别）",
    )
    analyze_parser.add_argument(
        "--sanitize",
        action="store_true",
        help="启用敏感信息脱敏（将医院名称等替换为 [脱敏]）",
    )
    analyze_parser.add_argument(
        "--sanitize-config",
        type=str,
        default=None,
        help="脱敏配置文件路径（JSON）",
    )
    analyze_parser.add_argument(
        "--sanitize-replacement",
        type=str,
        default="[脱敏]",
        help="脱敏替换标签（默认: [脱敏]）",
    )
    analyze_parser.add_argument(
        "--lang",
        type=str,
        default="zh",
        choices=["zh", "en"],
        help="界面语言（默认: zh）",
    )
    analyze_parser.add_argument(
        "--webhook-url",
        type=str,
        default=None,
        help="Webhook URL（如企业微信/钉钉机器人地址），启用后会将告警消息推送到此地址",
    )
    analyze_parser.add_argument(
        "--webhook-retry",
        type=int,
        default=3,
        help="Webhook 推送失败时的重试次数（默认: 3）",
    )
    analyze_parser.add_argument(
        "--webhook-lang",
        type=str,
        default="zh",
        choices=["zh", "en"],
        help="Webhook 消息语言（默认: zh）",
    )
    analyze_parser.add_argument(
        "--subscribe",
        type=str,
        default=None,
        help="告警订阅配置文件路径（YAML 格式），启用后根据订阅规则过滤矛盾并发送邮件告警",
    )
    analyze_parser.add_argument(
        "--smtp-host",
        type=str,
        default=None,
        help="SMTP 服务器地址（用于发送订阅邮件告警）",
    )
    analyze_parser.add_argument(
        "--smtp-port",
        type=int,
        default=587,
        help="SMTP 端口（默认: 587，支持 TLS）",
    )
    analyze_parser.add_argument(
        "--smtp-user",
        type=str,
        default=None,
        help="SMTP 用户名（用于发送订阅邮件告警）",
    )
    analyze_parser.add_argument(
        "--smtp-password",
        type=str,
        default=None,
        help="SMTP 密码（用于发送订阅邮件告警）",
    )
    analyze_parser.add_argument(
        "--from-email",
        type=str,
        default=None,
        help="发件人邮箱地址（用于发送订阅邮件告警）",
    )
    analyze_parser.add_argument(
        "--to-email",
        type=str,
        default=None,
        action="append",
        help="收件人邮箱地址（可多次指定，用于发送订阅邮件告警）",
    )
    analyze_parser.add_argument(
        "--subscribe-retry",
        type=int,
        default=3,
        help="邮件发送失败时的重试次数（默认: 3）",
    )
    analyze_parser.add_argument(
        "--subscribe-lang",
        type=str,
        default="zh",
        choices=["zh", "en"],
        help="订阅邮件语言（默认: zh）",
    )

    # report 子命令
    report_parser = subparsers.add_parser(
        "report",
        help="生成 HTML 可视化报告",
        description="读取分析结果，生成交互式 HTML 可视化报告，包含 EWMA 控制图和矛盾清单表格。",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
使用示例:
  # 基本报告生成
  python -m src.cli report --data-dir=data

  # 指定输出目录
  python -m src.cli report --data-dir=data --output-dir=my_reports

  # 使用自定义模板
  python -m src.cli report --template=my_template.html.j2 --output-dir=report_output
        """,
    )
    report_parser.add_argument(
        "--data-dir",
        type=str,
        default="data",
        help="包含 ewma_results.json 和 contradictions.json 的目录（默认: data）",
    )
    report_parser.add_argument(
        "--template",
        type=str,
        default="templates/dashboard.html.j2",
        help="HTML 模板文件路径（默认: templates/dashboard.html.j2）",
    )
    report_parser.add_argument(
        "--output-dir",
        type=str,
        default="report_output",
        help="HTML 报告输出目录（默认: report_output）",
    )
    report_parser.add_argument(
        "--sanitize",
        action="store_true",
        help="启用敏感信息脱敏（将医院名称等替换为 [脱敏]）",
    )
    report_parser.add_argument(
        "--sanitize-config",
        type=str,
        default=None,
        help="脱敏配置文件路径（JSON）",
    )
    report_parser.add_argument(
        "--sanitize-replacement",
        type=str,
        default="[脱敏]",
        help="脱敏替换标签（默认: [脱敏]）",
    )
    report_parser.add_argument(
        "--lang",
        type=str,
        default="zh",
        choices=["zh", "en"],
        help="界面语言（默认: zh）",
    )

    # replay 子命令
    replay_parser = subparsers.add_parser(
        "replay",
        help="启动回放模式，实时监控数据流",
        description="按时间线逐条处理模拟数据，实时输出告警日志，类似 tail -f 效果。用于演示和教学。",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
使用示例:
  # 基本回放（2秒间隔）
  python -m src.cli replay

  # 快速回放（0.3秒间隔）
  python -m src.cli replay --replay-interval=0.3

  # 指定季度数和矛盾率
  python -m src.cli replay --seasons=8 --contradiction-rate=0.4

  # 使用自定义指标配置
  python -m src.cli replay --config=data/metrics_config.yaml
        """,
    )
    replay_parser.add_argument(
        "--seasons",
        type=int,
        default=8,
        help="生成的季度数（默认: 8）",
    )
    replay_parser.add_argument(
        "--lambda",
        type=float,
        default=0.3,
        dest="lambda_",
        help="EWMA 平滑系数（默认: 0.3）",
    )
    replay_parser.add_argument(
        "--baseline-seasons",
        type=int,
        default=6,
        help="用于训练基线的历史季度数（默认: 6）",
    )
    replay_parser.add_argument(
        "--contradiction-rate",
        type=float,
        default=0.3,
        help="矛盾植入比例（默认: 0.3）",
    )
    replay_parser.add_argument(
        "--replay-interval",
        type=float,
        default=0.5,
        help="回放输出间隔（秒，默认: 0.5）",
    )
    replay_parser.add_argument(
        "--config",
        type=str,
        default=None,
        help="指标配置文件路径（YAML 格式）",
    )
    replay_parser.add_argument(
        "--lang",
        type=str,
        default="zh",
        choices=["zh", "en"],
        help="界面语言（默认: zh）",
    )

    # api 子命令
    api_parser = subparsers.add_parser(
        "api",
        help="启动 FastAPI Web API 服务器",
        description="启动 FastAPI Web API 服务器，提供 REST 接口供外部系统集成。",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
使用示例:
  # 启动 API 服务器（默认端口 8000）
  python -m src.cli api

  # 指定主机和端口
  python -m src.cli api --host 127.0.0.1 --port 8080
        """,
    )
    api_parser.add_argument(
        "--host",
        type=str,
        default="0.0.0.0",
        help="服务器地址（默认: 0.0.0.0）",
    )
    api_parser.add_argument(
        "--port",
        type=int,
        default=8000,
        help="服务器端口（默认: 8000）",
    )

    args = parser.parse_args()

    if args.command == "analyze" or args.command is None:
        results = analyze(
            data_dir=args.data_dir,
            lambda_=args.lambda_,
            baseline_seasons=args.baseline_seasons,
            output_json=args.output_json,
            rules_config=args.rules_config,
            verbose=args.verbose,
            sanitize=args.sanitize,
            sanitize_config=args.sanitize_config,
            sanitize_replacement=args.sanitize_replacement,
            webhook_url=args.webhook_url,
            webhook_retry=args.webhook_retry,
            webhook_lang=args.webhook_lang,
            subscribe_config=args.subscribe,
            smtp_host=args.smtp_host,
            smtp_port=args.smtp_port,
            smtp_user=args.smtp_user,
            smtp_password=args.smtp_password,
            from_email=args.from_email,
            to_emails=args.to_email,
            subscribe_retry=args.subscribe_retry,
            subscribe_lang=args.subscribe_lang,
        )
        print_analysis_report(results, output_json=args.output_json, lang=args.lang)
    elif args.command == "report":
        from src.report_generator import main as report_main
        # 修改默认参数
        sys.argv = [
            "report",
            "--ewma-results", f"{args.data_dir}/ewma_results.json",
            "--contradictions", f"{args.data_dir}/contradictions.json",
            "--template", args.template,
            "--output-dir", args.output_dir,
            "--lang", args.lang,
        ]
        if args.sanitize:
            sys.argv.extend([
                "--sanitize",
                "--sanitize-replacement", args.sanitize_replacement,
            ])
            if args.sanitize_config:
                sys.argv.extend(["--sanitize-config", args.sanitize_config])
        report_main()
    elif args.command == "replay":
        replay(
            seasons=args.seasons,
            lambda_=args.lambda_,
            baseline_seasons=args.baseline_seasons,
            contradiction_rate=args.contradiction_rate,
            interval=args.replay_interval,
            config_path=args.config,
            lang=args.lang,
        )
    elif args.command == "api":
        print(f"启动 API 服务器: http://{args.host}:{args.port}")
        print("API 文档: http://{args.host}:{args.port}/docs")
        print("按 Ctrl+C 停止服务器")
        uvicorn.run(api_app, host=args.host, port=args.port)
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
