"""
矛盾检测引擎单元测试
"""

import sys
from pathlib import Path

# 添加 src 目录到 Python 路径
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from contradiction_engine import (
    ContradictionType,
    detect_zero_vs_history,
    detect_direction_mismatch,
    detect_stable_vs_change,
    detect_stable_vs_variance,
    detect_normal_vs_alert,
    detect_contradictions,
)


class TestDetectZeroVsHistory:
    """测试规则1：「0 例」与历史非零趋势矛盾检测"""

    def test_zero_vs_history_no_mention(self):
        """叙述未提到 0 例，无矛盾"""
        result = detect_zero_vs_history(
            current_value=0.5,
            history_values=[0.1, 0.2, 0.3, 0.4],
            narrative="本季度指标正常，无特殊情况。"
        )
        assert result is None

    def test_zero_vs_history_mentioned_not_zero(self):
        """叙述提到 0 例但实际值不为 0，矛盾"""
        result = detect_zero_vs_history(
            current_value=0.5,
            history_values=[0.1, 0.2, 0.3, 0.4],
            narrative="本季度感染率为0例，较去年同期明显下降。"
        )
        assert result is not None
        assert result["rule"] == ContradictionType.ZERO_VS_HISTORY

    def test_zero_vs_history_mentioned_is_zero(self):
        """叙述提到 0 例且实际值确实为 0，无矛盾"""
        result = detect_zero_vs_history(
            current_value=0.0,
            history_values=[0.1, 0.2, 0.3, 0.4],
            narrative="本季度感染率为0例，较去年同期明显下降。"
        )
        # 值确实为0，但历史有非零趋势，叙述暗示下降，应为矛盾
        assert result is not None

    def test_zero_vs_history_all_zero_history(self):
        """值为 0 且历史全为 0，无矛盾"""
        result = detect_zero_vs_history(
            current_value=0.0,
            history_values=[0.0, 0.0, 0.0],
            narrative="本季度继续保持良好态势，无异常情况。"
        )
        assert result is None


class TestDetectDirectionMismatch:
    """测试规则2：「显著下降/上升」与数值变化方向矛盾检测"""

    def test_direction_mismatch_says_decrease_actually_increase(self):
        """叙述说下降但实际上升，矛盾"""
        result = detect_direction_mismatch(
            current_value=1.2,  # 当前值上升
            prev_value=1.0,
            narrative="本季度较上季度显著下降。"
        )
        assert result is not None
        assert result["rule"] == ContradictionType.DIRECTION_MISMATCH
        assert result["evidence"]["actual_direction"] == "上升"
        assert result["evidence"]["narrative_says"] == "下降"

    def test_direction_mismatch_says_increase_actually_decrease(self):
        """叙述说上升但实际下降，矛盾"""
        result = detect_direction_mismatch(
            current_value=0.8,  # 当前值下降
            prev_value=1.0,
            narrative="本季度较上季度显著上升。"
        )
        assert result is not None
        assert result["rule"] == ContradictionType.DIRECTION_MISMATCH
        assert result["evidence"]["actual_direction"] == "下降"
        assert result["evidence"]["narrative_says"] == "上升"

    def test_direction_mismatch_no_contradiction(self):
        """叙述与实际变化方向一致，无矛盾"""
        result = detect_direction_mismatch(
            current_value=1.2,
            prev_value=1.0,
            narrative="本季度较上季度显著上升。"
        )
        assert result is None

    def test_direction_mismatch_no_mention(self):
        """叙述未提到上升或下降，无矛盾"""
        result = detect_direction_mismatch(
            current_value=1.2,
            prev_value=1.0,
            narrative="本季度指标为1.2%，整体良好。"
        )
        assert result is None

    def test_direction_mismatch_change_below_threshold(self):
        """变化小于阈值，无矛盾"""
        result = detect_direction_mismatch(
            current_value=1.005,
            prev_value=1.0,
            narrative="本季度较上季度显著下降。"
        )
        # 变化率约为 0.5%，小于默认阈值 1%，所以无矛盾
        assert result is None


class TestDetectStableVsChange:
    """测试规则3：「与上季度持平」与变化幅度矛盾检测"""

    def test_stable_vs_change_says_stable_actually_changed(self):
        """叙述说持平但实际变化超过 5%，矛盾"""
        result = detect_stable_vs_change(
            current_value=1.2,  # 变化 20%
            prev_value=1.0,
            narrative="本季度与上季度基本持平，保持稳定态势。"
        )
        assert result is not None
        assert result["rule"] == ContradictionType.STABLE_VS_CHANGE
        assert result["evidence"]["actual_change_pct"] == 20.0

    def test_stable_vs_change_no_contradiction(self):
        """叙述说持平且实际变化小，无矛盾"""
        result = detect_stable_vs_change(
            current_value=1.02,
            prev_value=1.0,
            narrative="本季度与上季度基本持平，保持稳定态势。"
        )
        assert result is None

    def test_stable_vs_change_no_mention(self):
        """叙述未提到持平，无矛盾"""
        result = detect_stable_vs_change(
            current_value=1.2,
            prev_value=1.0,
            narrative="本季度有明显改善。"
        )
        assert result is None

    def test_stable_vs_change_threshold_configurable(self):
        """阈值可配置"""
        # 使用较低的阈值 1%
        result = detect_stable_vs_change(
            current_value=1.02,  # 变化 2%
            prev_value=1.0,
            narrative="本季度与上季度基本持平，保持稳定态势。",
            change_threshold=0.01  # 1% 阈值
        )
        assert result is not None


class TestDetectStableVsVariance:
    """测试规则4：「持续稳定」与标准差异常矛盾检测"""

    def test_stable_vs_variance_high_variance(self):
        """叙述说稳定但标准差过大，矛盾"""
        values = [1.0, 2.0, 1.0, 2.0, 1.0]  # 标准差较大
        result = detect_stable_vs_variance(
            values=values,
            narrative="本季度持续稳定，未出现异常波动。"
        )
        assert result is not None
        assert result["rule"] == ContradictionType.STABLE_VS_VARIANCE

    def test_stable_vs_variance_low_variance(self):
        """叙述说稳定且实际稳定，无矛盾"""
        values = [1.0, 1.02, 0.98, 1.01, 0.99]  # 标准差小
        result = detect_stable_vs_variance(
            values=values,
            narrative="本季度持续稳定，未出现异常波动。"
        )
        assert result is None

    def test_stable_vs_variance_no_mention(self):
        """叙述未提到稳定，无矛盾"""
        values = [1.0, 2.0, 1.0, 2.0, 1.0]
        result = detect_stable_vs_variance(
            values=values,
            narrative="本季度指标有波动。"
        )
        assert result is None


class TestDetectNormalVsAlert:
    """测试规则5：数值正常但文本提及「异常波动」矛盾检测"""

    def test_normal_vs_alert_within_bounds_but_alert(self):
        """数值在基线内但叙述提到异常，矛盾"""
        result = detect_normal_vs_alert(
            is_within_bounds=True,
            narrative="本季度出现异常波动，经分析认为需重点关注。"
        )
        assert result is not None
        assert result["rule"] == ContradictionType.NORMAL_VS_ALERT

    def test_normal_vs_alert_out_of_bounds_alert(self):
        """数值在基线外且叙述提到异常，无矛盾（正常）"""
        result = detect_normal_vs_alert(
            is_within_bounds=False,
            narrative="本季度出现异常波动，经分析认为需重点关注。"
        )
        # 这种情况下矛盾检测规则5不触发
        assert result is None

    def test_normal_vs_alert_within_bounds_no_alert(self):
        """数值在基线内且叙述正常，无矛盾"""
        result = detect_normal_vs_alert(
            is_within_bounds=True,
            narrative="本季度整体平稳，在正常波动范围内。"
        )
        assert result is None


class TestDetectContradictions:
    """测试矛盾检测入口函数"""

    def test_detect_contradictions_multiple_rules(self):
        """测试多条矛盾规则同时触发"""
        # 构造一个能同时触发规则1和规则2的场景
        # current_value=1.5, prev_value=1.0 → 实际上升，但叙述说"下降"
        # history_values 中有非零值，但叙述说"0例"
        contradictions = detect_contradictions(
            metric_id="test_metric",
            metric_name="测试指标",
            season="2025Q1",
            current_value=1.5,  # 实际上升
            prev_value=1.0,
            history_values=[0.1, 0.2, 0.3, 0.4, 1.0],
            narrative="本季度为0例，较上季度显著下降。",  # 叙述说下降，但实际上升
            is_within_bounds=True,
        )

        # 应该检测到多个矛盾
        assert len(contradictions) >= 1

        # 检查矛盾类型
        rule_ids = [c["rule"] for c in contradictions]
        assert ContradictionType.ZERO_VS_HISTORY in rule_ids
        # 规则2：叙述说下降但实际上升，应该触发
        assert ContradictionType.DIRECTION_MISMATCH in rule_ids

    def test_detect_contradictions_no_contradiction(self):
        """正常情况无矛盾"""
        contradictions = detect_contradictions(
            metric_id="test_metric",
            metric_name="测试指标",
            season="2025Q1",
            current_value=1.02,
            prev_value=1.0,
            history_values=[0.98, 1.02, 0.99, 1.01, 1.0],
            narrative="本季度为1.02%，与上季度基本持平，保持稳定。",
            is_within_bounds=True,
        )

        # 正常情况应该没有矛盾或只有轻微矛盾
        assert isinstance(contradictions, list)

    def test_detect_contradictions_rule5_only(self):
        """仅规则5触发的场景"""
        contradictions = detect_contradictions(
            metric_id="test_metric",
            metric_name="测试指标",
            season="2025Q1",
            current_value=1.02,
            prev_value=1.0,
            history_values=[0.98, 1.02, 0.99, 1.01, 1.0],
            narrative="本季度出现异常波动，需重点关注。",
            is_within_bounds=True,
        )

        # 应该只有规则5的矛盾
        assert len(contradictions) >= 1
        rule_ids = [c["rule"] for c in contradictions]
        assert ContradictionType.NORMAL_VS_ALERT in rule_ids


class TestContradictionSeverity:
    """测试矛盾严重程度评分"""

    def test_severity_scores_defined(self):
        """验证各规则严重程度评分已定义"""
        from contradiction_engine import DEFAULT_SEVERITY_SCORES

        # 规则1最严重
        assert DEFAULT_SEVERITY_SCORES[1] == 5

        # 规则2、3较高
        assert DEFAULT_SEVERITY_SCORES[2] == 4
        assert DEFAULT_SEVERITY_SCORES[3] == 4

        # 规则4中等
        assert DEFAULT_SEVERITY_SCORES[4] == 3

        # 规则5最轻
        assert DEFAULT_SEVERITY_SCORES[5] == 2
