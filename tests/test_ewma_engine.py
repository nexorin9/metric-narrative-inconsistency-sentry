"""
EWMA 引擎单元测试
"""

import sys
from pathlib import Path

# 添加 src 目录到 Python 路径
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from ewma_engine import (
    calculate_ewma,
    calculate_control_limits,
    calculate_sigma_from_data,
    train_baseline,
    check_within_bounds,
    process_metrics,
)


class TestCalculateEWMA:
    """测试 EWMA 计算"""

    def test_ewma_basic(self):
        """测试基本 EWMA 计算"""
        # EWMA_t = lambda * X_t + (1 - lambda) * EWMA_{t-1}
        # lambda=0.3, X_t=10, EWMA_{t-1}=8
        result = calculate_ewma(10.0, 8.0, 0.3)
        expected = 0.3 * 10.0 + 0.7 * 8.0
        assert abs(result - expected) < 1e-6

    def test_ewma_first_value(self):
        """测试首个 EWMA 值（初始化为第一个观测值）"""
        result = calculate_ewma(10.0, 10.0, 0.3)
        # 当 prev_ewma 等于 current_value 时，结果应等于 current_value
        assert result == 10.0

    def test_ewma_lambda_1(self):
        """测试 lambda=1 时，EWMA 等于当前值"""
        result = calculate_ewma(10.0, 5.0, 1.0)
        assert result == 10.0

    def test_ewma_lambda_0(self):
        """测试 lambda=0 时，EWMA 保持不变"""
        result = calculate_ewma(10.0, 8.0, 0.0)
        assert result == 8.0


class TestCalculateControlLimits:
    """测试控制限计算"""

    def test_control_limits_basic(self):
        """测试基本控制限计算"""
        sigma = 0.1
        lambda_ = 0.3
        n = 10
        target = 1.0

        ucl, lcl, cl = calculate_control_limits(sigma, lambda_, n, target)

        # CL 应该等于目标值
        assert cl == target

        # UCL 应该大于 LCL
        assert ucl > lcl

        # UCL 应该大于 target
        assert ucl > target

        # LCL 应该小于 target
        assert lcl < target

    def test_control_limits_symmetric(self):
        """测试控制限关于目标值对称"""
        sigma = 0.5
        lambda_ = 0.3
        n = 10
        target = 10.0

        ucl, lcl, cl = calculate_control_limits(sigma, lambda_, n, target)

        # 应该关于 target 对称
        assert abs((ucl - target) - (target - lcl)) < 1e-6


class TestCalculateSigma:
    """测试标准差计算"""

    def test_sigma_basic(self):
        """测试基本标准差计算"""
        values = [1.0, 2.0, 3.0, 4.0, 5.0]
        sigma = calculate_sigma_from_data(values)

        # 标准差应该大于 0
        assert sigma > 0

        # 验证计算的正确性（手动计算）
        import statistics
        expected = statistics.stdev(values)
        assert abs(sigma - expected) < 1e-6

    def test_sigma_single_value(self):
        """测试单个值返回 0"""
        sigma = calculate_sigma_from_data([1.0])
        assert sigma == 0.0

    def test_sigma_empty(self):
        """测试空列表返回 0"""
        sigma = calculate_sigma_from_data([])
        assert sigma == 0.0


class TestTrainBaseline:
    """测试基线训练"""

    def test_train_baseline_basic(self):
        """测试基本基线训练"""
        historical_values = [1.0, 1.1, 0.9, 1.05, 0.95, 1.02]
        result = train_baseline(historical_values, lambda_=0.3)

        # 应该包含所有必需字段
        assert "baseline_values" in result
        assert "lambda" in result
        assert "target" in result
        assert "sigma" in result
        assert "ucl" in result
        assert "lcl" in result
        assert "cl" in result
        assert "ewma_series" in result

        # 验证值
        assert result["lambda"] == 0.3
        assert result["baseline_values"] == historical_values
        assert len(result["ewma_series"]) == len(historical_values)

    def test_train_baseline_empty(self):
        """测试空数据返回错误"""
        result = train_baseline([], lambda_=0.3)
        assert "error" in result

    def test_train_baseline_target_calculation(self):
        """测试目标值计算"""
        values = [1.0, 2.0, 3.0, 4.0, 5.0]
        result = train_baseline(values, lambda_=0.3)

        expected_target = sum(values) / len(values)
        assert abs(result["target"] - expected_target) < 1e-6


class TestCheckWithinBounds:
    """测试基线内判断"""

    def test_within_bounds_true(self):
        """测试值在控制限内"""
        assert check_within_bounds(1.0, 1.5, 0.5) is True

    def test_within_bounds_equal_ucl(self):
        """测试值等于 UCL"""
        assert check_within_bounds(1.5, 1.5, 0.5) is True

    def test_within_bounds_equal_lcl(self):
        """测试值等于 LCL"""
        assert check_within_bounds(0.5, 1.5, 0.5) is True

    def test_within_bounds_false_above(self):
        """测试值高于 UCL"""
        assert check_within_bounds(2.0, 1.5, 0.5) is False

    def test_within_bounds_false_below(self):
        """测试值低于 LCL"""
        assert check_within_bounds(0.0, 1.5, 0.5) is False


class TestProcessMetrics:
    """测试批量指标处理"""

    def test_process_metrics_basic(self):
        """测试基本批量处理"""
        # 构建测试数据
        metric_data = {
            "metrics": [
                {
                    "metric_id": "test_metric",
                    "metric_name": "测试指标",
                    "hospital_id": "hospital_1",
                    "hospital_name": "测试医院",
                    "season": "2024Q1",
                    "value": 1.0,
                    "unit": "%",
                    "target": 1.0,
                },
                {
                    "metric_id": "test_metric",
                    "metric_name": "测试指标",
                    "hospital_id": "hospital_1",
                    "hospital_name": "测试医院",
                    "season": "2024Q2",
                    "value": 1.1,
                    "unit": "%",
                    "target": 1.0,
                },
                {
                    "metric_id": "test_metric",
                    "metric_name": "测试指标",
                    "hospital_id": "hospital_1",
                    "hospital_name": "测试医院",
                    "season": "2024Q3",
                    "value": 0.9,
                    "unit": "%",
                    "target": 1.0,
                },
                {
                    "metric_id": "test_metric",
                    "metric_name": "测试指标",
                    "hospital_id": "hospital_1",
                    "hospital_name": "测试医院",
                    "season": "2024Q4",
                    "value": 1.05,
                    "unit": "%",
                    "target": 1.0,
                },
                {
                    "metric_id": "test_metric",
                    "metric_name": "测试指标",
                    "hospital_id": "hospital_1",
                    "hospital_name": "测试医院",
                    "season": "2025Q1",
                    "value": 0.95,
                    "unit": "%",
                    "target": 1.0,
                },
                {
                    "metric_id": "test_metric",
                    "metric_name": "测试指标",
                    "hospital_id": "hospital_1",
                    "hospital_name": "测试医院",
                    "season": "2025Q2",
                    "value": 1.02,
                    "unit": "%",
                    "target": 1.0,
                },
                {
                    "metric_id": "test_metric",
                    "metric_name": "测试指标",
                    "hospital_id": "hospital_1",
                    "hospital_name": "测试医院",
                    "season": "2025Q3",
                    "value": 1.08,
                    "unit": "%",
                    "target": 1.0,
                },
                {
                    "metric_id": "test_metric",
                    "metric_name": "测试指标",
                    "hospital_id": "hospital_1",
                    "hospital_name": "测试医院",
                    "season": "2025Q4",
                    "value": 0.98,
                    "unit": "%",
                    "target": 1.0,
                },
            ]
        }

        result = process_metrics(metric_data, lambda_=0.3, baseline_seasons=6)

        # 验证结果结构
        assert "metric_results" in result
        assert "hospitals" in result
        assert len(result["metric_results"]) == 1

        metric_result = result["metric_results"][0]
        assert metric_result["metric_id"] == "test_metric"
        assert len(metric_result["current_values"]) == 2  # 8 个季度 - 6 个基线季度 = 2 个当前季度

    def test_process_metrics_multiple_hospitals(self):
        """测试多医院处理"""
        metric_data = {
            "metrics": [
                {
                    "metric_id": "test_metric",
                    "metric_name": "测试指标",
                    "hospital_id": "hospital_1",
                    "hospital_name": "医院1",
                    "season": "2024Q1",
                    "value": 1.0,
                    "unit": "%",
                    "target": 1.0,
                },
                {
                    "metric_id": "test_metric",
                    "metric_name": "测试指标",
                    "hospital_id": "hospital_1",
                    "hospital_name": "医院1",
                    "season": "2024Q2",
                    "value": 1.1,
                    "unit": "%",
                    "target": 1.0,
                },
                {
                    "metric_id": "test_metric",
                    "metric_name": "测试指标",
                    "hospital_id": "hospital_1",
                    "hospital_name": "医院1",
                    "season": "2024Q3",
                    "value": 0.9,
                    "unit": "%",
                    "target": 1.0,
                },
                {
                    "metric_id": "test_metric",
                    "metric_name": "测试指标",
                    "hospital_id": "hospital_1",
                    "hospital_name": "医院1",
                    "season": "2024Q4",
                    "value": 1.05,
                    "unit": "%",
                    "target": 1.0,
                },
                {
                    "metric_id": "test_metric",
                    "metric_name": "测试指标",
                    "hospital_id": "hospital_1",
                    "hospital_name": "医院1",
                    "season": "2025Q1",
                    "value": 0.95,
                    "unit": "%",
                    "target": 1.0,
                },
                {
                    "metric_id": "test_metric",
                    "metric_name": "测试指标",
                    "hospital_id": "hospital_1",
                    "hospital_name": "医院1",
                    "season": "2025Q2",
                    "value": 1.02,
                    "unit": "%",
                    "target": 1.0,
                },
                {
                    "metric_id": "test_metric",
                    "metric_name": "测试指标",
                    "hospital_id": "hospital_1",
                    "hospital_name": "医院1",
                    "season": "2025Q3",
                    "value": 1.08,
                    "unit": "%",
                    "target": 1.0,
                },
                {
                    "metric_id": "test_metric",
                    "metric_name": "测试指标",
                    "hospital_id": "hospital_1",
                    "hospital_name": "医院1",
                    "season": "2025Q4",
                    "value": 0.98,
                    "unit": "%",
                    "target": 1.0,
                },
                # 医院 2 的数据
                {
                    "metric_id": "test_metric",
                    "metric_name": "测试指标",
                    "hospital_id": "hospital_2",
                    "hospital_name": "医院2",
                    "season": "2024Q1",
                    "value": 1.2,
                    "unit": "%",
                    "target": 1.0,
                },
                {
                    "metric_id": "test_metric",
                    "metric_name": "测试指标",
                    "hospital_id": "hospital_2",
                    "hospital_name": "医院2",
                    "season": "2024Q2",
                    "value": 1.3,
                    "unit": "%",
                    "target": 1.0,
                },
                {
                    "metric_id": "test_metric",
                    "metric_name": "测试指标",
                    "hospital_id": "hospital_2",
                    "hospital_name": "医院2",
                    "season": "2024Q3",
                    "value": 1.1,
                    "unit": "%",
                    "target": 1.0,
                },
                {
                    "metric_id": "test_metric",
                    "metric_name": "测试指标",
                    "hospital_id": "hospital_2",
                    "hospital_name": "医院2",
                    "season": "2024Q4",
                    "value": 1.25,
                    "unit": "%",
                    "target": 1.0,
                },
                {
                    "metric_id": "test_metric",
                    "metric_name": "测试指标",
                    "hospital_id": "hospital_2",
                    "hospital_name": "医院2",
                    "season": "2025Q1",
                    "value": 1.15,
                    "unit": "%",
                    "target": 1.0,
                },
                {
                    "metric_id": "test_metric",
                    "metric_name": "测试指标",
                    "hospital_id": "hospital_2",
                    "hospital_name": "医院2",
                    "season": "2025Q2",
                    "value": 1.22,
                    "unit": "%",
                    "target": 1.0,
                },
                {
                    "metric_id": "test_metric",
                    "metric_name": "测试指标",
                    "hospital_id": "hospital_2",
                    "hospital_name": "医院2",
                    "season": "2025Q3",
                    "value": 1.28,
                    "unit": "%",
                    "target": 1.0,
                },
                {
                    "metric_id": "test_metric",
                    "metric_name": "测试指标",
                    "hospital_id": "hospital_2",
                    "hospital_name": "医院2",
                    "season": "2025Q4",
                    "value": 1.18,
                    "unit": "%",
                    "target": 1.0,
                },
            ]
        }

        result = process_metrics(metric_data, lambda_=0.3, baseline_seasons=6)

        # 验证结果结构
        assert len(result["hospitals"]) == 2
        assert len(result["metric_results"]) == 2  # 两个医院

        # 验证每个医院的结果
        for metric_result in result["metric_results"]:
            assert len(metric_result["current_values"]) == 2
