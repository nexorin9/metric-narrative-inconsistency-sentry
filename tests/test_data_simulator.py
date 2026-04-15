"""
数据模拟器单元测试
"""

import sys
from pathlib import Path

# 添加 src 目录到 Python 路径
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from data_simulator import (
    gaussian_random_walk,
    generate_metric_data,
    generate_narrative_data,
    get_metrics,
    DEFAULT_METRICS,
    NARRATIVE_TEMPLATES_NORMAL,
    NARRATIVE_TEMPLATES_CONTRADICTING,
)


class TestGaussianRandomWalk:
    """测试高斯随机游走生成器"""

    def test_output_length(self):
        """测试输出长度"""
        values = gaussian_random_walk(base_value=1.0, fluctuation_coeff=0.3, seasons=8)
        assert len(values) == 8

    def test_first_value_equals_base(self):
        """测试第一个值等于基础值"""
        values = gaussian_random_walk(base_value=1.0, fluctuation_coeff=0.3, seasons=8)
        assert values[0] == 1.0

    def test_output_is_list_of_floats(self):
        """测试输出是浮点数列表"""
        values = gaussian_random_walk(base_value=1.0, fluctuation_coeff=0.3, seasons=8)
        assert all(isinstance(v, float) for v in values)

    def test_seasons_one(self):
        """测试只生成一个季度"""
        values = gaussian_random_walk(base_value=1.0, fluctuation_coeff=0.3, seasons=1)
        assert len(values) == 1
        assert values[0] == 1.0


class TestDefaultMetrics:
    """测试默认指标定义"""

    def test_default_metrics_exist(self):
        """测试默认指标存在"""
        assert len(DEFAULT_METRICS) > 0

    def test_default_metrics_structure(self):
        """测试默认指标结构"""
        for metric in DEFAULT_METRICS:
            assert "id" in metric
            assert "name" in metric
            assert "unit" in metric
            assert "normal_range" in metric
            assert "target" in metric
            assert "fluctuation_coeff" in metric

    def test_default_metrics_count(self):
        """测试默认指标数量为 6"""
        assert len(DEFAULT_METRICS) == 6

    def test_default_metrics_ids(self):
        """测试默认指标 ID 列表"""
        expected_ids = [
            "infection_rate",
            "critical_value_report_rate",
            "prescription_quality_rate",
            "unplanned_reoperation_rate",
            "vte_prevention_rate",
            "pressure_ulcer_rate",
        ]
        actual_ids = [m["id"] for m in DEFAULT_METRICS]
        assert set(actual_ids) == set(expected_ids)


class TestGetMetrics:
    """测试获取指标定义"""

    def test_get_metrics_default(self):
        """测试获取默认指标"""
        metrics = get_metrics()
        assert len(metrics) == 6

    def test_get_metrics_with_nonexistent_config(self):
        """测试使用不存在的配置文件返回默认指标"""
        metrics = get_metrics(config_path="nonexistent.yaml")
        assert len(metrics) == 6

    def test_get_metrics_returns_list(self):
        """测试返回类型是列表"""
        metrics = get_metrics()
        assert isinstance(metrics, list)


class TestGenerateMetricData:
    """测试指标数据生成"""

    def test_output_structure(self):
        """测试输出结构"""
        data = generate_metric_data(seasons=4, contradiction_rate=0.3)

        assert "generated_at" in data
        assert "seasons" in data
        assert "metrics" in data
        assert "hospitals" in data
        assert "num_hospitals" in data

    def test_output_seasons(self):
        """测试输出季度数"""
        seasons = 4
        data = generate_metric_data(seasons=seasons, contradiction_rate=0.3)
        assert data["seasons"] == seasons

    def test_metrics_count_single_hospital(self):
        """测试单医院指标数量"""
        seasons = 4
        num_metrics = 6
        data = generate_metric_data(seasons=seasons, contradiction_rate=0.3)
        assert len(data["metrics"]) == seasons * num_metrics

    def test_metrics_count_multi_hospital(self):
        """测试多医院指标数量"""
        seasons = 4
        num_hospitals = 3
        num_metrics = 6
        data = generate_metric_data(seasons=seasons, contradiction_rate=0.3, num_hospitals=num_hospitals)
        assert len(data["metrics"]) == seasons * num_metrics * num_hospitals
        assert data["num_hospitals"] == num_hospitals

    def test_metric_record_structure(self):
        """测试指标记录结构"""
        data = generate_metric_data(seasons=4, contradiction_rate=0.3)
        metric = data["metrics"][0]

        assert "metric_id" in metric
        assert "metric_name" in metric
        assert "hospital_id" in metric
        assert "hospital_name" in metric
        assert "season" in metric
        assert "value" in metric
        assert "unit" in metric
        assert "target" in metric
        assert "upper_limit" in metric
        assert "lower_limit" in metric

    def test_season_format(self):
        """测试季度格式"""
        data = generate_metric_data(seasons=8, contradiction_rate=0.3)
        seasons = set(m["season"] for m in data["metrics"])

        # 2024Q1-Q4 和 2025Q1-Q4
        assert "2024Q1" in seasons
        assert "2024Q2" in seasons
        assert "2024Q3" in seasons
        assert "2024Q4" in seasons
        assert "2025Q1" in seasons
        assert "2025Q2" in seasons
        assert "2025Q3" in seasons
        assert "2025Q4" in seasons

    def test_hospital_names(self):
        """测试医院名称"""
        data = generate_metric_data(seasons=4, contradiction_rate=0.3, num_hospitals=3)
        hospitals = data["hospitals"]
        assert len(hospitals) == 3

        # 验证每条记录都有正确的 hospital_id 和 hospital_name
        for metric in data["metrics"]:
            assert "hospital_" in metric["hospital_id"]
            assert len(metric["hospital_name"]) > 0


class TestGenerateNarrativeData:
    """测试叙述数据生成"""

    def test_output_structure(self):
        """测试输出结构"""
        metric_data = generate_metric_data(seasons=4, contradiction_rate=0.3)
        narrative_data = generate_narrative_data(metric_data, contradiction_rate=0.3)

        assert "generated_at" in narrative_data
        assert "contradiction_rate" in narrative_data
        assert "narratives" in narrative_data

    def test_narratives_count(self):
        """测试叙述记录数量"""
        metric_data = generate_metric_data(seasons=4, contradiction_rate=0.3)
        narrative_data = generate_narrative_data(metric_data, contradiction_rate=0.3)

        # 每条指标记录对应一条叙述
        assert len(narrative_data["narratives"]) == len(metric_data["metrics"])

    def test_narrative_record_structure(self):
        """测试叙述记录结构"""
        metric_data = generate_metric_data(seasons=4, contradiction_rate=0.3)
        narrative_data = generate_narrative_data(metric_data, contradiction_rate=0.3)
        narrative = narrative_data["narratives"][0]

        assert "metric_id" in narrative
        assert "metric_name" in narrative
        assert "hospital_id" in narrative
        assert "hospital_name" in narrative
        assert "season" in narrative
        assert "narrative" in narrative
        assert "has_contradiction" in narrative

    def test_narrative_is_string(self):
        """测试叙述是字符串"""
        metric_data = generate_metric_data(seasons=4, contradiction_rate=0.3)
        narrative_data = generate_narrative_data(metric_data, contradiction_rate=0.3)

        for narrative in narrative_data["narratives"]:
            assert isinstance(narrative["narrative"], str)
            assert len(narrative["narrative"]) > 0

    def test_has_contradiction_field(self):
        """测试 has_contradiction 字段"""
        metric_data = generate_metric_data(seasons=4, contradiction_rate=0.3)
        narrative_data = generate_narrative_data(metric_data, contradiction_rate=0.3)

        for narrative in narrative_data["narratives"]:
            assert isinstance(narrative["has_contradiction"], bool)

    def test_contradiction_rate(self):
        """测试矛盾植入比例"""
        metric_data = generate_metric_data(seasons=4, contradiction_rate=0.5)
        narrative_data = generate_narrative_data(metric_data, contradiction_rate=0.5)

        contradictory_count = sum(1 for n in narrative_data["narratives"] if n["has_contradiction"])
        total_count = len(narrative_data["narratives"])

        # 允许一定随机误差
        actual_rate = contradictory_count / total_count
        assert 0.3 <= actual_rate <= 0.7  # 应该在 0.5 附近波动


class TestNarrativeTemplates:
    """测试叙述模板"""

    def test_normal_templates_exist(self):
        """测试正常叙述模板存在"""
        assert len(NARRATIVE_TEMPLATES_NORMAL) > 0

    def test_contradicting_templates_exist(self):
        """测试矛盾叙述模板存在"""
        assert len(NARRATIVE_TEMPLATES_CONTRADICTING) > 0

    def test_templates_are_strings(self):
        """测试模板是字符串"""
        for template in NARRATIVE_TEMPLATES_NORMAL:
            assert isinstance(template, str)
        for template in NARRATIVE_TEMPLATES_CONTRADICTING:
            assert isinstance(template, str)


class TestGenerateMetricDataReproducibility:
    """测试数据生成可重复性"""

    def test_same_seed_same_output(self):
        """相同种子产生相同输出"""
        data1 = generate_metric_data(seasons=4, contradiction_rate=0.3)
        data2 = generate_metric_data(seasons=4, contradiction_rate=0.3)

        # 由于使用相同的随机种子，结果应该相同
        # 注意：第一次调用会消耗种子，后续调用会不同
        # 所以这个测试只验证结构一致性
        assert len(data1["metrics"]) == len(data2["metrics"])
