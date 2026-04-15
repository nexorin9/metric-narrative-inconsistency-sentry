"""
指标时序数据 + 文本叙述模拟器

模拟生成医院近 8 个季度的敏感指标时序数据（感染率、危急值通报率、处方合格率、非计划再手术率、VTE预防率等），
每条记录包含：指标名称、季度、指标值、单位、目标值、上级允许波动范围。
同时模拟生成对应季度的质量报告文本叙述（部分故意植入叙述与数值矛盾）。
"""

import json
import random
import argparse
from datetime import datetime
from pathlib import Path
from typing import Any

import yaml

from sanitizer import Sanitizer, create_sanitizer


def load_metrics_from_yaml(config_path: str) -> list[dict[str, Any]]:
    """
    从 YAML 配置文件加载指标定义

    Args:
        config_path: YAML 配置文件路径

    Returns:
        指标定义列表
    """
    with open(config_path, "r", encoding="utf-8") as f:
        config = yaml.safe_load(f)
    return config.get("metrics", [])


# 指标元数据定义（默认内嵌）
DEFAULT_METRICS = [
    {
        "id": "infection_rate",
        "name": "院内感染率",
        "unit": "%",
        "normal_range": (0.5, 2.0),
        "target": 1.0,
        "fluctuation_coeff": 0.3,
        "description": "医院感染发生率",
    },
    {
        "id": "critical_value_report_rate",
        "name": "危急值通报率",
        "unit": "%",
        "normal_range": (95.0, 100.0),
        "target": 98.0,
        "fluctuation_coeff": 0.05,
        "description": "危急值在规定时间内通报比例",
    },
    {
        "id": "prescription_quality_rate",
        "name": "处方合格率",
        "unit": "%",
        "normal_range": (90.0, 100.0),
        "target": 95.0,
        "fluctuation_coeff": 0.05,
        "description": "处方合格比例",
    },
    {
        "id": "unplanned_reoperation_rate",
        "name": "非计划再手术率",
        "unit": "%",
        "normal_range": (0.5, 2.5),
        "target": 1.2,
        "fluctuation_coeff": 0.4,
        "description": "非计划再次手术比例",
    },
    {
        "id": "vte_prevention_rate",
        "name": "VTE预防率",
        "unit": "%",
        "normal_range": (70.0, 95.0),
        "target": 85.0,
        "fluctuation_coeff": 0.1,
        "description": "住院患者VTE风险评估与预防措施实施率",
    },
    {
        "id": "pressure_ulcer_rate",
        "name": "院内压疮发生率",
        "unit": "%",
        "normal_range": (0.1, 1.0),
        "target": 0.3,
        "fluctuation_coeff": 0.5,
        "description": "院内新发压疮比例",
    },
]


def get_metrics(config_path: str | None = None) -> list[dict[str, Any]]:
    """
    获取指标定义（优先从配置文件读取，否则使用默认定义）

    Args:
        config_path: YAML 配置文件路径

    Returns:
        指标定义列表
    """
    if config_path and Path(config_path).exists():
        return load_metrics_from_yaml(config_path)
    return DEFAULT_METRICS

# 文本叙述模板（正常叙述）
NARRATIVE_TEMPLATES_NORMAL = [
    "本季度{name}为{value}{unit}，整体平稳，在正常波动范围内。",
    "{name}为{value}{unit}，较上季度{trend}，符合预期。",
    "本季度{name}监测结果为{value}{unit}，保持在质量标准要求范围内。",
    "{name}为{value}{unit}，经分析认为本季度表现正常。",
    "本季度{name}为{value}{unit}，未见明显异常，继续保持关注。",
]

# 文本叙述模板（植入矛盾：数值正常但叙述异常）
NARRATIVE_TEMPLATES_CONTRADICTING = [
    # 规则1：「0 例」但历史非零趋势
    "本季度{name}为0例，较去年同期明显下降，控制效果显著。",
    # 规则2：「显著下降」但数值上升
    "本季度{name}较上季度显著下降，由上季度{prev_value}{unit}降至{value}{unit}。",
    # 规则3：「与上季度持平」但实际变化 > 5%
    "本季度{name}与上季度基本持平，保持稳定态势。",
    # 规则4：「持续稳定」但标准差 > 阈值
    "本季度{name}持续稳定，未出现异常波动。",
    # 规则5：数值在基线内但文本提及「异常波动」
    "本季度{name}出现异常波动，经分析认为需重点关注。",
]

# 趋势描述
TREND_UP = "上升"
TREND_DOWN = "下降"


def gaussian_random_walk(base_value: float, fluctuation_coeff: float, seasons: int = 8) -> list[float]:
    """
    实现高斯随机游走生成器（模拟自然波动）

    Args:
        base_value: 基础值
        fluctuation_coeff: 波动系数
        seasons: 生成的季度数

    Returns:
        生成的时序数据列表
    """
    values = [base_value]
    for _ in range(seasons - 1):
        drift = random.gauss(0, base_value * fluctuation_coeff * 0.3)
        new_value = values[-1] + drift
        # 确保值在合理范围内
        new_value = max(base_value * 0.3, min(base_value * 1.7, new_value))
        values.append(round(new_value, 4))
    return values


def generate_metric_data(
    seasons: int = 8,
    contradiction_rate: float = 0.3,
    metrics: list[dict[str, Any]] | None = None,
    num_hospitals: int = 1,
    hospital_names: list[str] | None = None,
) -> dict[str, Any]:
    """
    生成指标时序数据

    Args:
        seasons: 季度数
        contradiction_rate: 矛盾植入比例
        metrics: 指标定义列表（若为 None 则使用默认定义）
        num_hospitals: 医院数量（默认1，不启用多医院模式）
        hospital_names: 医院名称列表（若为 None 则自动生成）

    Returns:
        包含指标时序数据的字典
    """
    random.seed(42)  # 可重复性
    metric_records = []
    if metrics is None:
        metrics = DEFAULT_METRICS

    # 生成医院名称（如果未提供）
    if hospital_names is None:
        hospital_names = [f"医院{i+1}" for i in range(num_hospitals)]
    else:
        num_hospitals = len(hospital_names)

    for hospital_idx, hospital_name in enumerate(hospital_names):
        hospital_id = f"hospital_{hospital_idx + 1}"

        # 为每个医院生成略微不同的数据（使用不同的随机种子偏移）
        random.seed(42 + hospital_idx * 100)

        for metric in metrics:
            values = gaussian_random_walk(
                base_value=metric["target"],
                fluctuation_coeff=metric["fluctuation_coeff"],
                seasons=seasons
            )

            for season_idx in range(seasons):
                season = f"2024Q{season_idx + 1}" if season_idx < 4 else f"2025Q{season_idx - 3}"
                metric_records.append({
                    "metric_id": metric["id"],
                    "metric_name": metric["name"],
                    "hospital_id": hospital_id,
                    "hospital_name": hospital_name,
                    "season": season,
                    "value": values[season_idx],
                    "unit": metric["unit"],
                    "target": metric["target"],
                    "upper_limit": metric["normal_range"][1],
                    "lower_limit": metric["normal_range"][0],
                })

    return {
        "generated_at": datetime.now().isoformat(),
        "seasons": seasons,
        "num_hospitals": num_hospitals,
        "hospitals": [{"hospital_id": f"hospital_{i+1}", "hospital_name": name} for i, name in enumerate(hospital_names)],
        "metrics": metric_records
    }


def generate_narrative_data(
    metric_data: dict[str, Any],
    contradiction_rate: float = 0.3,
    metrics: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """
    生成文本叙述数据（部分植入矛盾）

    Args:
        metric_data: 指标时序数据
        contradiction_rate: 矛盾植入比例
        metrics: 指标定义列表（若为 None 则使用默认定义）

    Returns:
        包含文本叙述数据的字典
    """
    random.seed(42)
    narrative_records = []
    metrics_data = metric_data["metrics"]
    if metrics is None:
        metrics = DEFAULT_METRICS

    # 按 (hospital_id, metric_id) 分组，便于获取历史数据
    metrics_by_key: dict[tuple, list] = {}
    for record in metrics_data:
        key = (record.get("hospital_id", "default"), record["metric_id"])
        if key not in metrics_by_key:
            metrics_by_key[key] = []
        metrics_by_key[key].append(record)

    for key, records in metrics_by_key.items():
        hospital_id, metric_id = key
        metric_info = next((m for m in metrics if m["id"] == metric_id), None)
        if metric_info is None:
            continue

        for idx, record in enumerate(records):
            should_contradict = random.random() < contradiction_rate

            if should_contradict:
                # 植入矛盾叙述
                contradiction_type = random.randint(1, 5)
                narrative = generate_contradicting_narrative(
                    metric_info, record, records, idx, contradiction_type
                )
            else:
                # 正常叙述
                narrative = generate_normal_narrative(metric_info, record, records, idx)

            narrative_records.append({
                "metric_id": metric_id,
                "metric_name": record["metric_name"],
                "hospital_id": hospital_id,
                "hospital_name": record.get("hospital_name", "默认医院"),
                "season": record["season"],
                "narrative": narrative,
                "has_contradiction": should_contradict,
            })

    return {
        "generated_at": datetime.now().isoformat(),
        "contradiction_rate": contradiction_rate,
        "narratives": narrative_records
    }


def generate_normal_narrative(
    metric_info: dict,
    current_record: dict,
    all_records: list,
    idx: int,
) -> str:
    """生成正常叙述"""
    template = random.choice(NARRATIVE_TEMPLATES_NORMAL)
    value = current_record["value"]

    # 计算趋势
    if idx > 0:
        prev_value = all_records[idx - 1]["value"]
        if value > prev_value:
            trend = TREND_UP
        elif value < prev_value:
            trend = TREND_DOWN
        else:
            trend = "持平"
    else:
        trend = "持平"

    return template.format(
        name=metric_info["name"],
        value=value,
        unit=metric_info["unit"],
        trend=trend,
    )


def generate_contradicting_narrative(
    metric_info: dict,
    current_record: dict,
    all_records: list,
    idx: int,
    contradiction_type: int,
) -> str:
    """根据矛盾类型生成矛盾叙述"""
    value = current_record["value"]
    prev_value = all_records[idx - 1]["value"] if idx > 0 else value

    if contradiction_type == 1:
        # 规则1：「0 例」但历史非零趋势（适用于低概率事件）
        if "rate" in metric_info["id"] or metric_info["unit"] == "%":
            return f"本季度{metric_info['name']}为0例，较去年同期明显下降，控制效果显著。"
        else:
            return f"本季度{metric_info['name']}继续保持良好态势，无异常情况。"

    elif contradiction_type == 2:
        # 规则2：「显著下降」但数值实际上升
        return f"本季度{metric_info['name']}较上季度显著下降，由上季度{prev_value}{metric_info['unit']}降至{value}{metric_info['unit']}。"

    elif contradiction_type == 3:
        # 规则3：「与上季度持平」但实际变化 > 5%
        change_pct = abs((value - prev_value) / prev_value * 100) if prev_value != 0 else 0
        return f"本季度{metric_info['name']}与上季度基本持平，保持稳定态势。"

    elif contradiction_type == 4:
        # 规则4：「持续稳定」但标准差 > 阈值
        return f"本季度{metric_info['name']}持续稳定，未出现异常波动。"

    else:
        # 规则5：数值在基线内但文本提及「异常波动」
        return f"本季度{metric_info['name']}出现异常波动，经分析认为需重点关注。"


def generate_metric_stream(
    seasons: int = 8,
    contradiction_rate: float = 0.3,
    metrics: list[dict[str, Any]] | None = None,
    num_hospitals: int = 1,
    hospital_names: list[str] | None = None,
    interval: float = 0.5,
) -> dict[str, Any]:
    """
    生成指标时序数据（流式版本，逐条输出）

    Args:
        seasons: 季度数
        contradiction_rate: 矛盾植入比例
        metrics: 指标定义列表
        num_hospitals: 医院数量
        hospital_names: 医院名称列表
        interval: 输出间隔（秒）

    Yields:
        包含单条指标记录和对应叙述的字典
    """
    import time
    random.seed(42)
    if metrics is None:
        metrics = DEFAULT_METRICS

    # 生成医院名称
    if hospital_names is None:
        hospital_names = [f"医院{i+1}" for i in range(num_hospitals)]
    else:
        num_hospitals = len(hospital_names)

    # 预先生成所有数据
    all_data = []
    for hospital_idx, hospital_name in enumerate(hospital_names):
        hospital_id = f"hospital_{hospital_idx + 1}"
        random.seed(42 + hospital_idx * 100)

        for metric in metrics:
            values = gaussian_random_walk(
                base_value=metric["target"],
                fluctuation_coeff=metric["fluctuation_coeff"],
                seasons=seasons
            )

            for season_idx in range(seasons):
                season = f"2024Q{season_idx + 1}" if season_idx < 4 else f"2025Q{season_idx - 3}"
                metric_record = {
                    "metric_id": metric["id"],
                    "metric_name": metric["name"],
                    "hospital_id": hospital_id,
                    "hospital_name": hospital_name,
                    "season": season,
                    "value": values[season_idx],
                    "unit": metric["unit"],
                    "target": metric["target"],
                    "upper_limit": metric["normal_range"][1],
                    "lower_limit": metric["normal_range"][0],
                }
                all_data.append(metric_record)

    # 按时间线排序（hospital_id, metric_id, season）
    all_data.sort(key=lambda x: (x["hospital_id"], x["metric_id"], x["season"]))

    # 生成叙述数据映射
    narrative_map = {}
    metric_data_full = {"metrics": all_data}
    narrative_data = generate_narrative_data(metric_data_full, contradiction_rate, metrics)
    for nar in narrative_data["narratives"]:
        key = (nar["hospital_id"], nar["metric_id"], nar["season"])
        narrative_map[key] = nar

    # 逐条输出
    for record in all_data:
        key = (record["hospital_id"], record["metric_id"], record["season"])
        narrative = narrative_map.get(key, {})
        yield {
            "metric": record,
            "narrative": narrative.get("narrative", ""),
            "has_contradiction": narrative.get("has_contradiction", False),
        }
        if interval > 0:
            time.sleep(interval)


def main():
    parser = argparse.ArgumentParser(description="生成医院敏感指标模拟数据")
    parser.add_argument("--seasons", type=int, default=8, help="生成的季度数")
    parser.add_argument("--contradiction-rate", type=float, default=0.3, help="矛盾植入比例")
    parser.add_argument("--data-dir", type=str, default="data", help="数据输出目录")
    parser.add_argument("--config", type=str, default=None, help="指标配置文件路径 (YAML)")
    parser.add_argument("--hospitals", type=int, default=1, help="医院数量（默认1，不启用多医院模式）")
    parser.add_argument("--output", type=str, default=None, help="输出文件名（多医院模式时自动添加 _hospital_N 后缀）")
    parser.add_argument("--replay", action="store_true", help="启用回放模式，逐条输出数据")
    parser.add_argument("--replay-interval", type=float, default=0.5, help="回放模式输出间隔（秒，默认 0.5）")
    parser.add_argument("--sanitize", action="store_true", help="启用敏感信息脱敏（将医院名称等替换为 [脱敏]）")
    parser.add_argument("--sanitize-config", type=str, default=None, help="脱敏配置文件路径（JSON）")
    parser.add_argument("--sanitize-replacement", type=str, default="[脱敏]", help="脱敏替换标签（默认 [脱敏]）")
    parser.add_argument("--import", dest="import_file", type=str, default=None, help="导入 CSV/Excel 文件路径，自动转换为 JSON 格式")
    parser.add_argument("--import-type", dest="import_type", choices=["metric", "narrative"], default="metric", help="导入数据类型（默认: metric）")
    parser.add_argument("--import-hospital-id", dest="import_hospital_id", type=str, default="default", help="导入数据的默认医院 ID（默认: default）")
    parser.add_argument("--import-hospital-name", dest="import_hospital_name", type=str, default="导入数据", help="导入数据的默认医院名称（默认: 导入数据）")
    args = parser.parse_args()

    data_dir = Path(args.data_dir)
    data_dir.mkdir(parents=True, exist_ok=True)

    # 加载指标配置
    metrics = get_metrics(args.config)
    if args.config:
        print(f"已从配置文件加载指标定义: {args.config}")
        print(f"  加载指标数: {len(metrics)}")

    # 导入模式
    if args.import_file:
        from data_import import import_file_with_auto_detect
        print(f"导入模式：从 {args.import_file} 导入数据")
        result, warnings = import_file_with_auto_detect(
            args.import_file,
            data_type=args.import_type,
            hospital_id=args.import_hospital_id,
            hospital_name=args.import_hospital_name,
        )
        # 保存导入的数据
        if args.import_type == "metric":
            output_path = data_dir / "metric_data.json"
            with open(output_path, "w", encoding="utf-8") as f:
                json.dump(result, f, ensure_ascii=False, indent=2)
            print(f"指标数据已保存到: {output_path}")
            print(f"  导入记录数: {len(result.get('metrics', []))}")
        else:
            output_path = data_dir / "narrative_data.json"
            with open(output_path, "w", encoding="utf-8") as f:
                json.dump(result, f, ensure_ascii=False, indent=2)
            print(f"叙述数据已保存到: {output_path}")
            print(f"  导入记录数: {len(result.get('narratives', []))}")
        return

    # 回放模式
    if args.replay:
        print("回放模式：按时间线逐条输出数据（按 Ctrl+C 停止）")
        print("-" * 60)
        for idx, item in enumerate(generate_metric_stream(
            seasons=args.seasons,
            contradiction_rate=args.contradiction_rate,
            metrics=metrics,
            num_hospitals=args.hospitals,
            interval=args.replay_interval,
        ), 1):
            metric = item["metric"]
            print(f"[{idx}] {metric['hospital_name']} | {metric['season']} | {metric['metric_name']}: {metric['value']}{metric['unit']}")
            if item["has_contradiction"]:
                print(f"     ⚠ 叙述: {item['narrative'][:60]}...")
        return

    # 生成指标数据
    metric_data = generate_metric_data(
        seasons=args.seasons,
        contradiction_rate=args.contradiction_rate,
        metrics=metrics,
        num_hospitals=args.hospitals,
    )

    # 生成叙述数据
    narrative_data = generate_narrative_data(metric_data, contradiction_rate=args.contradiction_rate, metrics=metrics)

    # 敏感信息脱敏
    sanitizer = None
    if args.sanitize:
        sanitizer = create_sanitizer(
            config_path=args.sanitize_config,
            replacement=args.sanitize_replacement,
        )
        metric_data = sanitizer.sanitize_metric_data(metric_data)
        narrative_data = sanitizer.sanitize_narrative_data(narrative_data)
        print(f"敏感信息脱敏已启用（替换标签: {args.sanitize_replacement}）")

    metric_output_path = data_dir / "metric_data.json"
    with open(metric_output_path, "w", encoding="utf-8") as f:
        json.dump(metric_data, f, ensure_ascii=False, indent=2)
    print(f"指标数据已保存到: {metric_output_path}")
    print(f"  医院数: {metric_data.get('num_hospitals', 1)}")
    print(f"  医院列表: {[h['hospital_name'] for h in metric_data.get('hospitals', [])]}")

    narrative_output_path = data_dir / "narrative_data.json"
    with open(narrative_output_path, "w", encoding="utf-8") as f:
        json.dump(narrative_data, f, ensure_ascii=False, indent=2)
    print(f"叙述数据已保存到: {narrative_output_path}")

    # 统计摘要
    total = len(narrative_data["narratives"])
    contradictory = sum(1 for n in narrative_data["narratives"] if n["has_contradiction"])
    print(f"\n数据生成完成:")
    print(f"  总记录数: {total}")
    print(f"  植入矛盾数: {contradictory} ({contradictory/total*100:.1f}%)")


if __name__ == "__main__":
    main()
