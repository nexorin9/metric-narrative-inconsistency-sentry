"""
文本-数值矛盾检测规则引擎

定义并实现文本-数值矛盾检测规则：
规则1：「0 例」但历史非零趋势 → 矛盾
规则2：「显著下降」但数值上升 → 矛盾
规则3：「与上季度持平」但实际变化 > 5% → 矛盾
规则4：「持续稳定」但标准差 > 阈值 → 矛盾
规则5：数值在基线内但文本提及「异常波动」→ 矛盾

支持从 YAML 配置文件加载规则配置。

输出矛盾清单（指标名、季度、矛盾类型、矛盾描述、数值证据、文本证据）。

性能优化：使用 numpy 向量化计算替代 Python 循环。
"""

import json
import argparse
import statistics
import re
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

import numpy as np

try:
    import yaml
    HAS_YAML = True
except ImportError:
    HAS_YAML = False


class ContradictionType:
    """矛盾类型枚举"""
    ZERO_VS_HISTORY = 1  # 「0 例」但历史非零趋势
    DIRECTION_MISMATCH = 2  # 「显著下降/上升」与数值变化方向矛盾
    STABLE_VS_CHANGE = 3  # 「与上季度持平」与变化幅度矛盾
    STABLE_VS_VARIANCE = 4  # 「持续稳定」与标准差异常矛盾
    NORMAL_VS_ALERT = 5  # 数值正常但文本提及「异常波动」


# 矛盾类型描述
CONTRADICTION_DESCRIPTIONS = {
    ContradictionType.ZERO_VS_HISTORY: "「0 例」但历史非零趋势",
    ContradictionType.DIRECTION_MISMATCH: "「显著下降/上升」与数值变化方向矛盾",
    ContradictionType.STABLE_VS_CHANGE: "「与上季度持平」与变化幅度矛盾",
    ContradictionType.STABLE_VS_VARIANCE: "「持续稳定」与标准差异常矛盾",
    ContradictionType.NORMAL_VS_ALERT: "数值正常但文本提及「异常波动」",
}


# 严重程度评分映射（默认，可被 YAML 配置覆盖）
DEFAULT_SEVERITY_SCORES = {
    1: 5,  # ZERO_VS_HISTORY - 最严重
    2: 4,  # DIRECTION_MISMATCH
    3: 4,  # STABLE_VS_CHANGE
    4: 3,  # STABLE_VS_VARIANCE
    5: 2,  # NORMAL_VS_ALERT - 最轻微
}


# 规则注册表（支持动态注册）
class RuleRegistry:
    """规则注册表，用于动态管理矛盾检测规则"""

    def __init__(self):
        self._rules: Dict[int, Dict[str, Any]] = {}
        self._detectors: Dict[int, Callable] = {}
        self._severity_scores: Dict[int, int] = DEFAULT_SEVERITY_SCORES.copy()

    def register_rule(self, rule_config: Dict[str, Any], detector: Callable) -> None:
        """注册一个规则到注册表"""
        rule_id = rule_config["id"]
        self._rules[rule_id] = rule_config
        self._detectors[rule_id] = detector
        if "severity_score" in rule_config:
            self._severity_scores[rule_id] = rule_config["severity_score"]

    def get_rule_config(self, rule_id: int) -> Optional[Dict[str, Any]]:
        """获取规则配置"""
        return self._rules.get(rule_id)

    def get_detector(self, rule_id: int) -> Optional[Callable]:
        """获取规则检测器"""
        return self._detectors.get(rule_id)

    def get_all_rule_ids(self) -> List[int]:
        """获取所有已注册规则的ID列表"""
        return list(self._rules.keys())

    def get_severity_score(self, rule_id: int) -> int:
        """获取规则的严重程度评分"""
        return self._severity_scores.get(rule_id, 2)

    def load_from_yaml(self, yaml_path: str) -> None:
        """从 YAML 文件加载规则配置"""
        if not HAS_YAML:
            raise ImportError("pyyaml is required to load rules from YAML. Install with: pip install pyyaml")

        with open(yaml_path, "r", encoding="utf-8") as f:
            config = yaml.safe_load(f)

        rules = config.get("rules", [])
        for rule_config in rules:
            rule_id = rule_config["id"]
            self._rules[rule_id] = rule_config
            if "severity_score" in rule_config:
                self._severity_scores[rule_id] = rule_config["severity_score"]


# 全局规则注册表
_g_rule_registry = RuleRegistry()


def get_rule_registry() -> RuleRegistry:
    """获取全局规则注册表"""
    return _g_rule_registry


def load_rules_from_yaml(yaml_path: str) -> None:
    """从 YAML 文件加载规则配置到全局注册表"""
    _g_rule_registry.load_from_yaml(yaml_path)


def detect_zero_vs_history(
    current_value: float,
    history_values: list[float],
    narrative: str,
    rule_config: Optional[Dict[str, Any]] = None,
) -> dict[str, Any] | None:
    """
    规则1检测：「0 例」但历史非零趋势

    如果叙述中提到"0例"但实际值明显不为0，则矛盾
    适用于：叙述称"0例"但实际值非0，或值=0但历史全为0（无下降趋势）

    Args:
        rule_config: 可选的规则配置字典，支持以下键：
            - trigger_keywords: 检查叙述中的触发关键词列表
            - positive_context_keywords: 正面叙述关键词（暗示改善）
            - value_threshold: 判定"非0"的阈值
    """
    # 从配置或使用默认值
    trigger_keywords = rule_config.get("trigger_keywords", ["0例"]) if rule_config else ["0例"]
    positive_context_keywords = rule_config.get("positive_context_keywords", ["下降", "减少", "控制", "改善", "显著下降"]) if rule_config else ["下降", "减少", "控制", "改善", "显著下降"]
    value_threshold = rule_config.get("value_threshold", 0.001) if rule_config else 0.001

    # 检查叙述是否提到"0例"
    if not any(keyword in narrative for keyword in trigger_keywords):
        return None

    # 如果实际值明显不为0（> 阈值），则矛盾（叙述与数值不符）
    if current_value > value_threshold:
        return {
            "rule": ContradictionType.ZERO_VS_HISTORY,
            "description": CONTRADICTION_DESCRIPTIONS[ContradictionType.ZERO_VS_HISTORY],
            "evidence": {
                "current_value": current_value,
                "narrative_claims": "0例",
                "history_avg": sum(history_values) / len(history_values) if history_values else 0,
                "history_values": history_values,
            },
            "narrative_excerpt": narrative[:100],
        }

    # 如果值确实为0，检查历史是否有非零趋势
    non_zero_history = [v for v in history_values if v != 0]
    if not non_zero_history:
        # 值=0且历史全0，无矛盾
        return None

    # 检查叙述是否暗示"下降"或"控制好"
    if not any(word in narrative for word in positive_context_keywords):
        return None

    return {
        "rule": ContradictionType.ZERO_VS_HISTORY,
        "description": CONTRADICTION_DESCRIPTIONS[ContradictionType.ZERO_VS_HISTORY],
        "evidence": {
            "current_value": current_value,
            "history_avg": sum(history_values) / len(history_values) if history_values else 0,
            "history_values": history_values,
        },
        "narrative_excerpt": narrative[:100],
    }


def detect_direction_mismatch(
    current_value: float,
    prev_value: float,
    narrative: str,
    threshold: float = 0.01,
    rule_config: Optional[Dict[str, Any]] = None,
) -> dict[str, Any] | None:
    """
    规则2检测：「显著下降」但数值上升（或反之）

    检查叙述中提到的趋势与实际数值变化方向是否矛盾

    Args:
        rule_config: 可选的规则配置字典，支持以下键：
            - decrease_keywords: 下降相关关键词列表
            - increase_keywords: 上升相关关键词列表
            - change_threshold: 变化率阈值
    """
    if prev_value == 0:
        return None

    # 从配置或使用默认值
    decrease_keywords = rule_config.get("decrease_keywords", ["下降", "减少", "降低", "回落"]) if rule_config else ["下降", "减少", "降低", "回落"]
    increase_keywords = rule_config.get("increase_keywords", ["上升", "增加", "增长", "升高"]) if rule_config else ["上升", "增加", "增长", "升高"]
    change_threshold = rule_config.get("change_threshold", threshold) if rule_config else threshold

    actual_change = (current_value - prev_value) / prev_value

    # 检查叙述关键词
    says_decrease = any(word in narrative for word in decrease_keywords)
    says_increase = any(word in narrative for word in increase_keywords)

    # 实际上升但叙述说下降
    if says_decrease and actual_change > change_threshold:
        return {
            "rule": ContradictionType.DIRECTION_MISMATCH,
            "description": CONTRADICTION_DESCRIPTIONS[ContradictionType.DIRECTION_MISMATCH],
            "evidence": {
                "current_value": current_value,
                "prev_value": prev_value,
                "actual_change_pct": round(actual_change * 100, 2),
                "narrative_says": "下降",
                "actual_direction": "上升",
            },
            "narrative_excerpt": narrative[:100],
        }

    # 实际下降但叙述说上升
    if says_increase and actual_change < -change_threshold:
        return {
            "rule": ContradictionType.DIRECTION_MISMATCH,
            "description": CONTRADICTION_DESCRIPTIONS[ContradictionType.DIRECTION_MISMATCH],
            "evidence": {
                "current_value": current_value,
                "prev_value": prev_value,
                "actual_change_pct": round(actual_change * 100, 2),
                "narrative_says": "上升",
                "actual_direction": "下降",
            },
            "narrative_excerpt": narrative[:100],
        }

    return None


def detect_stable_vs_change(
    current_value: float,
    prev_value: float,
    narrative: str,
    change_threshold: float = 0.05,
    rule_config: Optional[Dict[str, Any]] = None,
) -> dict[str, Any] | None:
    """
    规则3检测：「与上季度持平」但实际变化 > 5%

    如果叙述声称"持平"但实际变化超过阈值，则矛盾

    Args:
        rule_config: 可选的规则配置字典，支持以下键：
            - stable_keywords: 稳定相关关键词列表
            - change_threshold: 变化幅度阈值（比例）
    """
    if prev_value == 0:
        return None

    # 从配置或使用默认值
    stable_keywords = rule_config.get("stable_keywords", ["持平", "稳定", "基本不变", "差不多"]) if rule_config else ["持平", "稳定", "基本不变", "差不多"]
    threshold = rule_config.get("change_threshold", change_threshold) if rule_config else change_threshold

    actual_change = abs((current_value - prev_value) / prev_value)

    # 检查叙述关键词
    says_stable = any(word in narrative for word in stable_keywords)

    if says_stable and actual_change > threshold:
        return {
            "rule": ContradictionType.STABLE_VS_CHANGE,
            "description": CONTRADICTION_DESCRIPTIONS[ContradictionType.STABLE_VS_CHANGE],
            "evidence": {
                "current_value": current_value,
                "prev_value": prev_value,
                "actual_change_pct": round(actual_change * 100, 2),
                "threshold_pct": threshold * 100,
            },
            "narrative_excerpt": narrative[:100],
        }

    return None


def detect_stable_vs_variance(
    values: list[float],
    narrative: str,
    variance_threshold: float = 0.1,
    rule_config: Optional[Dict[str, Any]] = None,
) -> dict[str, Any] | None:
    """
    规则4检测：「持续稳定」但标准差 > 阈值

    如果叙述声称"持续稳定"但数据标准差过大，则矛盾

    Args:
        rule_config: 可选的规则配置字典，支持以下键：
            - stable_keywords: 稳定相关关键词列表
            - variance_threshold: 变异系数(CV)阈值
            - min_periods: 最少需要的历史数据条数
    """
    # 从配置或使用默认值
    stable_keywords = rule_config.get("stable_keywords", ["持续稳定", "平稳", "稳定", "无异常"]) if rule_config else ["持续稳定", "平稳", "稳定", "无异常"]
    threshold = rule_config.get("variance_threshold", variance_threshold) if rule_config else variance_threshold
    min_periods = rule_config.get("min_periods", 2) if rule_config else 2

    if len(values) < min_periods:
        return None

    # 使用 numpy 向量化计算
    arr = np.array(values, dtype=np.float64)
    mean = float(np.mean(arr))
    if mean == 0:
        return None

    stdev = float(np.std(arr, ddof=1))  # 使用 numpy 计算样本标准差 (ddof=1)
    cv = stdev / mean  # 变异系数

    says_stable = any(word in narrative for word in stable_keywords)

    if says_stable and cv > threshold:
        return {
            "rule": ContradictionType.STABLE_VS_VARIANCE,
            "description": CONTRADICTION_DESCRIPTIONS[ContradictionType.STABLE_VS_VARIANCE],
            "evidence": {
                "values": values,
                "mean": mean,
                "stdev": stdev,
                "cv": round(cv, 4),
                "threshold": threshold,
            },
            "narrative_excerpt": narrative[:100],
        }

    return None


def detect_normal_vs_alert(
    is_within_bounds: bool,
    narrative: str,
    rule_config: Optional[Dict[str, Any]] = None,
) -> dict[str, Any] | None:
    """
    规则5检测：数值在基线内但文本提及「异常波动」

    如果 EWMA 显示数值正常，但叙述提到"异常波动"等警示词，则矛盾

    Args:
        rule_config: 可选的规则配置字典，支持以下键：
            - alert_keywords: 警示相关关键词列表
    """
    if is_within_bounds:
        alert_keywords = rule_config.get("alert_keywords", ["异常波动", "异常", "需重点关注", "警示", "警告"]) if rule_config else ["异常波动", "异常", "需重点关注", "警示", "警告"]
        if any(word in narrative for word in alert_keywords):
            return {
                "rule": ContradictionType.NORMAL_VS_ALERT,
                "description": CONTRADICTION_DESCRIPTIONS[ContradictionType.NORMAL_VS_ALERT],
                "evidence": {
                    "within_bounds": True,
                    "alert_triggered": True,
                },
                "narrative_excerpt": narrative[:100],
            }

    return None


def detect_contradictions(
    metric_id: str,
    metric_name: str,
    season: str,
    current_value: float,
    prev_value: float | None,
    history_values: list[float],
    narrative: str,
    is_within_bounds: bool = True,
    rule_configs: Optional[Dict[int, Dict[str, Any]]] = None,
) -> list[dict[str, Any]]:
    """
    对单条记录运行所有矛盾检测规则

    Args:
        metric_id: 指标ID
        metric_name: 指标名称
        season: 季度
        current_value: 当前值
        prev_value: 上期值
        history_values: 历史值列表
        narrative: 叙述文本
        is_within_bounds: 是否在 EWMA 基线内
        rule_configs: 规则配置字典 {rule_id: config_dict}，如果为 None 则使用默认参数

    Returns:
        矛盾列表（可能有多个矛盾）
    """
    contradictions = []
    rule_configs = rule_configs or {}

    # 规则1
    rule1_config = rule_configs.get(ContradictionType.ZERO_VS_HISTORY)
    result = detect_zero_vs_history(current_value, history_values, narrative, rule1_config)
    if result:
        contradictions.append(result)

    # 规则2
    if prev_value is not None:
        rule2_config = rule_configs.get(ContradictionType.DIRECTION_MISMATCH)
        result = detect_direction_mismatch(current_value, prev_value, narrative, rule_config=rule2_config)
        if result:
            contradictions.append(result)

        # 规则3
        rule3_config = rule_configs.get(ContradictionType.STABLE_VS_CHANGE)
        result = detect_stable_vs_change(current_value, prev_value, narrative, rule_config=rule3_config)
        if result:
            contradictions.append(result)

    # 规则4
    rule4_config = rule_configs.get(ContradictionType.STABLE_VS_VARIANCE)
    result = detect_stable_vs_variance(history_values + [current_value], narrative, rule_config=rule4_config)
    if result:
        contradictions.append(result)

    # 规则5
    rule5_config = rule_configs.get(ContradictionType.NORMAL_VS_ALERT)
    result = detect_normal_vs_alert(is_within_bounds, narrative, rule5_config)
    if result:
        contradictions.append(result)

    return contradictions


# 矛盾检测状态追踪器（用于增量检测）
class ContradictionStateTracker:
    """矛盾检测增量更新状态追踪器"""

    def __init__(self):
        # 按 (hospital_id, metric_id) 存储历史记录
        self.history: dict[tuple, list[dict]] = {}
        # 累计矛盾数
        self.total_contradictions = 0
        # 矛盾记录列表
        self.contradiction_records: list[dict] = []

    def update(
        self,
        metric_id: str,
        metric_name: str,
        hospital_id: str,
        hospital_name: str,
        season: str,
        current_value: float,
        narrative: str,
        ewma_result: dict[str, Any],
        rule_configs: Optional[Dict[int, Dict[str, Any]]] = None,
    ) -> list[dict[str, Any]]:
        """
        增量更新单条记录的矛盾检测

        Args:
            metric_id: 指标ID
            metric_name: 指标名称
            hospital_id: 医院ID
            hospital_name: 医院名称
            season: 季度
            current_value: 当前值
            narrative: 叙述文本
            ewma_result: EWMA 分析结果（包含 is_within_bounds 等）
            rule_configs: 规则配置

        Returns:
            新检测到的矛盾列表
        """
        key = (hospital_id, metric_id)

        # 获取历史记录
        if key not in self.history:
            self.history[key] = []

        history_records = self.history[key]
        history_values = [r["value"] for r in history_records]
        prev_value = history_records[-1]["value"] if history_records else None

        # 检测矛盾
        contradictions = detect_contradictions(
            metric_id=metric_id,
            metric_name=metric_name,
            season=season,
            current_value=current_value,
            prev_value=prev_value,
            history_values=history_values,
            narrative=narrative,
            is_within_bounds=ewma_result.get("is_within_bounds", True),
            rule_configs=rule_configs,
        )

        # 更新历史记录
        history_records.append({
            "season": season,
            "value": current_value,
            "narrative": narrative,
        })
        # 保持历史记录不超过 10 条
        if len(history_records) > 10:
            history_records = history_records[-10:]
        self.history[key] = history_records

        # 处理检测到的矛盾
        new_contradictions = []
        for contr in contradictions:
            rule_id = contr.get("rule", 5)
            severity_score = _g_rule_registry.get_severity_score(rule_id)
            record = {
                "metric_id": metric_id,
                "metric_name": metric_name,
                "hospital_id": hospital_id,
                "hospital_name": hospital_name,
                "season": season,
                "current_value": current_value,
                "narrative": narrative,
                "severity_score": severity_score,
                **contr,
            }
            new_contradictions.append(record)
            self.contradiction_records.append(record)
            self.total_contradictions += 1

        return new_contradictions

    def get_total_count(self) -> int:
        """获取累计矛盾总数"""
        return self.total_contradictions

    def get_recent_contradictions(self, limit: int = 10) -> list[dict]:
        """获取最近检测到的矛盾"""
        return self.contradiction_records[-limit:]

    def get_all_contradictions(self) -> list[dict]:
        """获取所有矛盾记录"""
        return self.contradiction_records


def process_contradictions(
    ewma_results: dict[str, Any],
    narrative_data: dict[str, Any],
    metric_data: dict[str, Any] | None = None,
    rules_config_path: Optional[str] = None,
) -> dict[str, Any]:
    """
    批量处理矛盾检测（支持多医院）

    Args:
        ewma_results: EWMA 分析结果
        narrative_data: 文本叙述数据
        metric_data: 指标时序数据（用于补充历史数值）
        rules_config_path: 规则配置文件路径（YAML），如果为 None 则使用默认硬编码规则

    Returns:
        矛盾检测结果（包含 hospitals 列表）
    """
    # 加载规则配置
    rule_configs: Dict[int, Dict[str, Any]] = {}
    if rules_config_path:
        with open(rules_config_path, "r", encoding="utf-8") as f:
            config = yaml.safe_load(f)
        for rule in config.get("rules", []):
            rule_configs[rule["id"]] = rule
    narratives = narrative_data.get("narratives", [])
    metric_results = ewma_results.get("metric_results", [])

    # 提取医院列表
    hospitals = ewma_results.get("hospitals", [{"hospital_id": "default", "hospital_name": "默认医院"}])

    # 按 (hospital_id, metric_id, season) 建立索引 - EWMA 当前值
    ewma_index: dict[tuple, dict] = {}
    for mr in metric_results:
        metric_id = mr["metric_id"]
        hospital_id = mr.get("hospital_id", "default")
        baseline = mr.get("baseline", {})
        for cv in mr.get("current_values", []):
            key = (hospital_id, metric_id, cv["season"])
            ewma_index[key] = {
                "value": cv["value"],
                "ewma_value": cv.get("ewma_value"),
                "is_within_bounds": cv.get("is_within_bounds", True),
                "ucl": cv.get("ucl", baseline.get("ucl")),
                "lcl": cv.get("lcl", baseline.get("lcl")),
            }

    # 从 metric_data 建立指标季节到数值的映射（补充所有季节的数值）
    metric_value_index: dict[tuple, dict] = {}
    if metric_data:
        for record in metric_data.get("metrics", []):
            key = (record.get("hospital_id", "default"), record["metric_id"], record["season"])
            metric_value_index[key] = {
                "value": record["value"],
            }

    all_contradictions = []

    # 按 (hospital_id, metric_id) 分组叙述
    narratives_by_key: dict[tuple, list] = {}
    for n in narratives:
        key = (n.get("hospital_id", "default"), n["metric_id"])
        if key not in narratives_by_key:
            narratives_by_key[key] = []
        narratives_by_key[key].append(n)

    for key, metric_narratives in narratives_by_key.items():
        hospital_id, metric_id = key

        # 按季节排序
        sorted_narratives = sorted(metric_narratives, key=lambda x: x["season"])

        for idx, nar in enumerate(sorted_narratives):
            season = nar["season"]
            ewma_key = (hospital_id, metric_id, season)

            # 获取当前值：优先从 ewma_index，不存在则从 metric_value_index
            current_value = None
            is_within_bounds = True
            if ewma_key in ewma_index:
                current_value = ewma_index[ewma_key]["value"]
                is_within_bounds = ewma_index[ewma_key]["is_within_bounds"]
            elif ewma_key in metric_value_index:
                current_value = metric_value_index[ewma_key]["value"]
                # 如果没有 EWMA 数据，假设在基线内（规则5使用）
                is_within_bounds = True

            if current_value is None:
                continue

            # 获取前一个值
            prev_value = None
            if idx > 0:
                prev_season = sorted_narratives[idx - 1]["season"]
                prev_key = (hospital_id, metric_id, prev_season)
                if prev_key in ewma_index:
                    prev_value = ewma_index[prev_key]["value"]
                elif prev_key in metric_value_index:
                    prev_value = metric_value_index[prev_key]["value"]

            # 获取历史值（取前5个季度）
            history_values = []
            for i in range(max(0, idx - 5), idx):
                hist_season = sorted_narratives[i]["season"]
                hist_key = (hospital_id, metric_id, hist_season)
                if hist_key in ewma_index:
                    history_values.append(ewma_index[hist_key]["value"])
                elif hist_key in metric_value_index:
                    history_values.append(metric_value_index[hist_key]["value"])

            # 检测矛盾
            contradictions = detect_contradictions(
                metric_id=metric_id,
                metric_name=nar["metric_name"],
                season=season,
                current_value=current_value,
                prev_value=prev_value,
                history_values=history_values,
                narrative=nar["narrative"],
                is_within_bounds=is_within_bounds,
                rule_configs=rule_configs,
            )

            if contradictions:
                for contr in contradictions:
                    rule_id = contr.get("rule", 5)
                    severity_score = _g_rule_registry.get_severity_score(rule_id)
                    all_contradictions.append({
                        "metric_id": metric_id,
                        "metric_name": nar["metric_name"],
                        "hospital_id": hospital_id,
                        "hospital_name": nar.get("hospital_name", "默认医院"),
                        "season": season,
                        "current_value": current_value,
                        "narrative": nar["narrative"],
                        "severity_score": severity_score,
                        **contr,
                    })

    return {
        "detected_at": datetime.now().isoformat(),
        "total_contradictions": len(all_contradictions),
        "hospitals": hospitals,
        "contradictions": all_contradictions,
    }


def main():
    parser = argparse.ArgumentParser(description="文本-数值矛盾检测")
    parser.add_argument("--ewma-results", type=str, default="data/ewma_results.json", help="EWMA 分析结果")
    parser.add_argument("--narrative-data", type=str, default="data/narrative_data.json", help="叙述数据")
    parser.add_argument("--metric-data", type=str, default="data/metric_data.json", help="指标时序数据")
    parser.add_argument("--output", type=str, default="data/contradictions.json", help="输出文件路径")
    parser.add_argument("--rules-config", type=str, default=None, help="规则配置文件路径（YAML）")
    args = parser.parse_args()

    # 加载数据
    with open(args.ewma_results, "r", encoding="utf-8") as f:
        ewma_results = json.load(f)
    with open(args.narrative_data, "r", encoding="utf-8") as f:
        narrative_data = json.load(f)

    # 加载指标数据（用于补充历史数值）
    metric_data = None
    metric_data_path = Path(args.metric_data)
    if metric_data_path.exists():
        with open(metric_data_path, "r", encoding="utf-8") as f:
            metric_data = json.load(f)

    # 检测矛盾（支持规则配置化）
    results = process_contradictions(ewma_results, narrative_data, metric_data, args.rules_config)

    # 保存结果
    output_path = Path(args.output)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=2)
    print(f"矛盾检测结果已保存到: {output_path}")

    # 打印摘要
    print(f"\n检测摘要:")
    print(f"  检测到矛盾总数: {results['total_contradictions']}")

    # 按类型统计
    by_type: dict[int, int] = {}
    for contr in results["contradictions"]:
        rule = contr["rule"]
        by_type[rule] = by_type.get(rule, 0) + 1

    for rule, count in sorted(by_type.items(), key=lambda x: -x[1]):
        desc = CONTRADICTION_DESCRIPTIONS.get(rule, "未知")
        print(f"  规则{int(rule)} ({desc}): {count}")


if __name__ == "__main__":
    main()
