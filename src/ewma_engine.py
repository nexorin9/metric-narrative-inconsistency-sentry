"""
EWMA 控制图引擎

用历史数据（默认前6个季度）训练 EWMA 控制图参数（lambda=0.3），
计算各指标的 UCL/LCL/CL，对当前季度数值判断是否在基线内，
输出各指标的 EWMA 统计量。

性能优化：使用 numpy 向量化计算替代 Python for 循环。
"""

import json
import argparse
from datetime import datetime
from pathlib import Path
from typing import Any

import numpy as np
import yaml


def load_metrics_from_yaml(config_path: str) -> dict[str, dict[str, Any]]:
    """
    从 YAML 配置文件加载指标元数据

    Args:
        config_path: YAML 配置文件路径

    Returns:
        指标ID -> 指标配置字典
    """
    with open(config_path, "r", encoding="utf-8") as f:
        config = yaml.safe_load(f)
    metrics = config.get("metrics", [])
    return {m["id"]: m for m in metrics}


def calculate_ewma(current_value: float, prev_ewma: float, lambda_: float) -> float:
    """
    计算 EWMA 统计量

    EWMA_t = lambda * X_t + (1 - lambda) * EWMA_{t-1}

    Args:
        current_value: 当前观测值
        prev_ewma: 前一个 EWMA 值
        lambda_: 平滑系数 (0 < lambda <= 1)

    Returns:
        EWMA 统计量
    """
    return lambda_ * current_value + (1 - lambda_) * prev_ewma


def calculate_control_limits(
    sigma: float,
    lambda_: float,
    n: int,
    target: float,
) -> tuple[float, float, float]:
    """
    计算 EWMA 控制图的 UCL/LCL/CL

    UCL = target + 3 * sigma * sqrt(lambda / (2 - lambda) * (1 - (1 - lambda)^{2t}))
    LCL = target - 3 * sigma * sqrt(lambda / (2 - lambda) * (1 - (1 - lambda)^{2t}))
    CL = target

    对于稳态 (t -> infinity): UCL/LCL = target +/- 3 * sigma * sqrt(lambda / (2 - lambda))

    Args:
        sigma: 过程标准差
        lambda_: 平滑系数
        n: 样本数
        target: 目标值

    Returns:
        (ucl, lcl, cl) 控制限
    """
    # 使用稳态公式
    k = 3  # 控制限系数
    asymptotic_factor = (lambda_ / (2 - lambda_)) ** 0.5
    margin = k * sigma * asymptotic_factor
    cl = target
    ucl = target + margin
    lcl = target - margin
    return ucl, lcl, cl


def calculate_sigma_from_data(values: list[float]) -> float:
    """从数据计算标准差"""
    import statistics
    if len(values) < 2:
        return 0.0
    return statistics.stdev(values)


def train_baseline(
    historical_values: list[float],
    lambda_: float = 0.3,
) -> dict[str, Any]:
    """
    使用历史数据训练 EWMA 基线

    Args:
        historical_values: 历史数据列表
        lambda_: 平滑系数

    Returns:
        包含基线参数的字典
    """
    if not historical_values:
        return {"error": "No historical data provided"}

    # 使用 numpy 向量化计算
    arr = np.array(historical_values, dtype=np.float64)
    n = len(arr)

    sigma = float(np.std(arr, ddof=1))  # 使用 numpy 计算标准差 (ddof=1 相当于 statistics.stdev)
    target = float(np.mean(arr))

    ucl, lcl, cl = calculate_control_limits(
        sigma=sigma,
        lambda_=lambda_,
        n=n,
        target=target,
    )

    # 使用 numpy 向量化计算 EWMA 序列
    # EWMA_t = lambda * X_t + (1 - lambda) * EWMA_{t-1}
    # 展开: EWMA_t = lambda * X_t + lambda * (1-lambda) * X_{t-1} + ... + (1-lambda)^t * EWMA_0
    ewma_values = np.zeros(n, dtype=np.float64)
    ewma_values[0] = arr[0]
    for i in range(1, n):
        ewma_values[i] = lambda_ * arr[i] + (1 - lambda_) * ewma_values[i - 1]

    return {
        "baseline_values": historical_values,
        "lambda": lambda_,
        "target": target,
        "sigma": sigma,
        "ucl": ucl,
        "lcl": lcl,
        "cl": cl,
        "ewma_series": ewma_values.tolist(),
    }


def check_within_bounds(
    current_value: float,
    ucl: float,
    lcl: float,
) -> bool:
    """
    判断当前值是否在控制限内

    Args:
        current_value: 当前值
        ucl: 上控制限
        lcl: 下控制限

    Returns:
        是否在基线内
    """
    return lcl <= current_value <= ucl


# EWMA 基线状态追踪器（用于增量更新）
class EWMAStateTracker:
    """EWMA 增量更新状态追踪器"""

    def __init__(self, lambda_: float = 0.3):
        self.lambda_ = lambda_
        # 按 (hospital_id, metric_id) 存储状态
        self.states: dict[tuple, dict] = {}

    def update(
        self,
        metric_id: str,
        hospital_id: str,
        metric_name: str,
        current_value: float,
        baseline: dict[str, Any],
        unit: str = "",
        hospital_name: str = "默认医院",
    ) -> dict[str, Any]:
        """
        增量更新单条指标的 EWMA 状态

        Args:
            metric_id: 指标ID
            hospital_id: 医院ID
            metric_name: 指标名称
            current_value: 当前值
            baseline: 基线参数（ucl, lcl, cl, target 等）
            unit: 单位
            hospital_name: 医院名称

        Returns:
            更新后的状态信息
        """
        key = (hospital_id, metric_id)
        ucl = baseline.get("ucl", float("inf"))
        lcl = baseline.get("lcl", float("-inf"))

        if key not in self.states:
            # 初始化新指标的状态
            self.states[key] = {
                "metric_id": metric_id,
                "metric_name": metric_name,
                "hospital_id": hospital_id,
                "hospital_name": hospital_name,
                "unit": unit,
                "baseline": baseline,
                "ewma_value": current_value,  # 初始化为当前值
                "history_values": [current_value],
            }

        state = self.states[key]
        prev_ewma = state["ewma_value"]

        # 计算新的 EWMA 值
        new_ewma = calculate_ewma(current_value, prev_ewma, self.lambda_)
        within_bounds = check_within_bounds(current_value, ucl, lcl)

        # 更新状态
        state["ewma_value"] = new_ewma
        state["history_values"].append(current_value)
        # 保持历史值不超过 10 条
        if len(state["history_values"]) > 10:
            state["history_values"] = state["history_values"][-10:]

        return {
            "metric_id": metric_id,
            "metric_name": metric_name,
            "hospital_id": hospital_id,
            "hospital_name": hospital_name,
            "season": None,  # 流式模式没有季节信息
            "value": current_value,
            "ewma_value": round(new_ewma, 4),
            "ucl": ucl,
            "lcl": lcl,
            "cl": baseline.get("cl", 0),
            "is_within_bounds": within_bounds,
        }

    def get_state(self, metric_id: str, hospital_id: str) -> dict | None:
        """获取指标状态"""
        key = (hospital_id, metric_id)
        return self.states.get(key)

    def get_all_baselines(self) -> list[dict]:
        """获取所有指标的基线信息"""
        baselines = []
        for key, state in self.states.items():
            baselines.append({
                "metric_id": state["metric_id"],
                "metric_name": state["metric_name"],
                "hospital_id": state["hospital_id"],
                "hospital_name": state["hospital_name"],
                "unit": state["unit"],
                "baseline": state["baseline"],
            })
        return baselines


def process_metrics(
    metric_data: dict[str, Any],
    lambda_: float = 0.3,
    baseline_seasons: int = 6,
    metric_configs: dict[str, dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """
    批量处理多指标 EWMA 分析（支持多医院）

    Args:
        metric_data: 指标时序数据
        lambda_: 平滑系数
        baseline_seasons: 用于训练基线的季度数

    Returns:
        EWMA 分析结果（包含 hospitals 列表）
    """
    metrics = metric_data.get("metrics", [])

    # 检查是否有多医院数据
    has_hospital_data = any("hospital_id" in record for record in metrics)

    if has_hospital_data:
        # 多医院模式：按 (hospital_id, metric_id) 分组
        metrics_by_key: dict[tuple, list] = {}
        for record in metrics:
            key = (record["hospital_id"], record["metric_id"])
            if key not in metrics_by_key:
                metrics_by_key[key] = []
            metrics_by_key[key].append(record)

        # 提取医院列表
        hospitals = []
        seen_hospitals = {}
        for record in metrics:
            hid = record.get("hospital_id")
            if hid and hid not in seen_hospitals:
                seen_hospitals[hid] = {
                    "hospital_id": hid,
                    "hospital_name": record.get("hospital_name", hid),
                }
                hospitals.append(seen_hospitals[hid])
        hospitals.sort(key=lambda x: x["hospital_id"])
    else:
        # 单医院模式
        metrics_by_key = {}
        for record in metrics:
            key = ("default", record["metric_id"])
            if key not in metrics_by_key:
                metrics_by_key[key] = []
            metrics_by_key[key].append(record)
        hospitals = [{"hospital_id": "default", "hospital_name": "默认医院"}]

    results = {
        "processed_at": datetime.now().isoformat(),
        "lambda": lambda_,
        "baseline_seasons": baseline_seasons,
        "hospitals": hospitals,
        "metric_results": [],
    }

    for key, records in metrics_by_key.items():
        hospital_id, metric_id = key

        # 按时间排序
        records = sorted(records, key=lambda x: x["season"])

        # 分割基线和当前数据
        baseline_records = records[:baseline_seasons]
        current_records = records[baseline_seasons:]

        # 获取基线值
        baseline_values = [r["value"] for r in baseline_records]

        # 训练基线
        baseline_info = train_baseline(baseline_values, lambda_)

        # 对当前值进行检测
        # 优先使用配置文件中的元数据，否则使用记录中的数据
        if metric_configs and metric_id in metric_configs:
            cfg = metric_configs[metric_id]
            metric_name = cfg.get("name", records[0]["metric_name"])
            unit = cfg.get("unit", records[0]["unit"])
            config_target = cfg.get("target", records[0]["target"])
        else:
            metric_name = records[0]["metric_name"]
            unit = records[0]["unit"]
            config_target = records[0]["target"]

        metric_result = {
            "metric_id": metric_id,
            "metric_name": metric_name,
            "hospital_id": hospital_id,
            "hospital_name": records[0].get("hospital_name", "默认医院"),
            "unit": unit,
            "target": baseline_info.get("target", config_target),
            "baseline": {
                "ucl": baseline_info.get("ucl"),
                "lcl": baseline_info.get("lcl"),
                "cl": baseline_info.get("cl"),
                "sigma": baseline_info.get("sigma"),
                "seasons": baseline_seasons,
            },
            "current_values": [],
        }

        # 初始化 EWMA 为基线最后一个值
        last_ewma = baseline_info["ewma_series"][-1] if baseline_info.get("ewma_series") else baseline_info.get("target", 0)

        # 使用 numpy 向量化边界检查
        ucl = baseline_info["ucl"]
        lcl = baseline_info["lcl"]
        cl = baseline_info["cl"]

        # 预先提取所有当前值用于向量化边界检查
        current_values_list = [record["value"] for record in current_records]
        if current_values_list:
            values_arr = np.array(current_values_list, dtype=np.float64)
            # 向量化边界判断
            within_bounds_arr = (values_arr >= lcl) & (values_arr <= ucl)

        for idx, record in enumerate(current_records):
            current_value = record["value"]
            current_ewma = calculate_ewma(current_value, last_ewma, lambda_)
            within_bounds = bool(within_bounds_arr[idx]) if idx < len(within_bounds_arr) else True

            metric_result["current_values"].append({
                "season": record["season"],
                "value": current_value,
                "ewma_value": round(current_ewma, 4),
                "ucl": ucl,
                "lcl": lcl,
                "cl": cl,
                "is_within_bounds": within_bounds,
            })
            last_ewma = current_ewma

        results["metric_results"].append(metric_result)

    return results


def calculate_mse(actual: list[float], predicted: list[float]) -> float:
    """计算均方误差（使用 numpy 向量化）"""
    if len(actual) != len(predicted):
        return float("inf")
    if not actual:
        return float("inf")
    actual_arr = np.array(actual, dtype=np.float64)
    pred_arr = np.array(predicted, dtype=np.float64)
    mse = np.mean((actual_arr - pred_arr) ** 2)
    return float(mse)


def calculate_baseline_hit_rate(
    metric_data: dict[str, Any],
    lambda_: float,
    baseline_seasons: int,
) -> float:
    """
    计算基线命中率（当前值在控制限内的比例）

    使用 numpy 向量化优化：对所有指标的当前值批量计算 EWMA 和判断。

    Args:
        metric_data: 指标时序数据
        lambda_: 平滑系数
        baseline_seasons: 用于训练基线的季度数

    Returns:
        基线命中率 (0-1)
    """
    metrics = metric_data.get("metrics", [])

    # 按指标分组
    metrics_by_id: dict[str, list] = {}
    for record in metrics:
        metric_id = record["metric_id"]
        if metric_id not in metrics_by_id:
            metrics_by_id[metric_id] = []
        metrics_by_id[metric_id].append(record)

    total_current = 0
    within_bounds_count = 0

    for metric_id, records in metrics_by_id.items():
        # 按时间排序
        records = sorted(records, key=lambda x: x["season"])

        # 需要足够的数据
        if len(records) <= baseline_seasons:
            continue

        # 分割基线和当前数据
        baseline_records = records[:baseline_seasons]
        current_records = records[baseline_seasons:]

        # 获取基线值
        baseline_values = [r["value"] for r in baseline_records]

        # 训练基线
        baseline_info = train_baseline(baseline_values, lambda_)
        ucl = baseline_info.get("ucl", float("inf"))
        lcl = baseline_info.get("lcl", float("-inf"))

        # 批量获取当前值
        current_values = [r["value"] for r in current_records]
        if not current_values:
            continue

        # 向量化计算 EWMA 序列
        arr = np.array(current_values, dtype=np.float64)
        n = len(arr)
        ewma_values = np.zeros(n, dtype=np.float64)
        ewma_values[0] = lambda_ * arr[0] + (1 - lambda_) * (baseline_info["ewma_series"][-1] if baseline_info.get("ewma_series") else baseline_info.get("target", 0))
        for i in range(1, n):
            ewma_values[i] = lambda_ * arr[i] + (1 - lambda_) * ewma_values[i - 1]

        # 向量化判断是否在基线内
        within_bounds_arr = (arr >= lcl) & (arr <= ucl)
        within_bounds_count += int(np.sum(within_bounds_arr))
        total_current += n

    if total_current == 0:
        return 0.0
    return within_bounds_count / total_current


def calculate_stability_score(
    metric_data: dict[str, Any],
    lambda_: float,
    baseline_seasons: int,
) -> float:
    """
    计算稳定性评分

    评分 = 基线命中率（越高越好）+ 惩罚项（EWMA 波动越小越好）

    使用 numpy 向量化优化。

    Args:
        metric_data: 指标时序数据
        lambda_: 平滑系数
        baseline_seasons: 用于训练基线的季度数

    Returns:
        稳定性评分（越高越好）
    """
    metrics = metric_data.get("metrics", [])

    # 按指标分组
    metrics_by_id: dict[str, list] = {}
    for record in metrics:
        metric_id = record["metric_id"]
        if metric_id not in metrics_by_id:
            metrics_by_id[metric_id] = []
        metrics_by_id[metric_id].append(record)

    # 计算 EWMA 序列的整体波动性
    total_variance = 0.0
    total_records = 0

    for metric_id, records in metrics_by_id.items():
        records = sorted(records, key=lambda x: x["season"])

        if len(records) <= baseline_seasons:
            continue

        baseline_records = records[:baseline_seasons]
        current_records = records[baseline_seasons:]

        baseline_values = [r["value"] for r in baseline_records]
        baseline_info = train_baseline(baseline_values, lambda_)

        # 批量获取当前值
        current_values = [r["value"] for r in current_records]
        if not current_values:
            continue

        # 向量化计算 EWMA 序列
        arr = np.array(current_values, dtype=np.float64)
        n = len(arr)
        ewma_values = np.zeros(n, dtype=np.float64)
        ewma_values[0] = lambda_ * arr[0] + (1 - lambda_) * (baseline_info["ewma_series"][-1] if baseline_info.get("ewma_series") else baseline_info.get("target", 0))
        for i in range(1, n):
            ewma_values[i] = lambda_ * arr[i] + (1 - lambda_) * ewma_values[i - 1]

        # 使用 numpy 向量化计算方差
        if n > 1:
            variance = float(np.var(ewma_values, ddof=0))  # 总体方差
            total_variance += variance
            total_records += 1

    # 平均波动性
    avg_variance = total_variance / total_records if total_records > 0 else float("inf")

    # 计算基线命中率
    hit_rate = calculate_baseline_hit_rate(metric_data, lambda_, baseline_seasons)

    # 稳定性评分 = 基线命中率 - 归一化波动性（波动性越低越好，所以用减法）
    # 波动性归一化：假设波动性在 0-1 之间比较合理
    normalized_variance = min(avg_variance, 1.0)  # 上限为 1

    # 综合评分：基线命中率 * 0.7 + (1 - 归一化波动性) * 0.3
    stability_score = hit_rate * 0.7 + (1 - normalized_variance) * 0.3

    return stability_score


def auto_tune_parameters(
    metric_data: dict[str, Any],
    lambda_range: tuple[float, float] = (0.1, 0.5),
    lambda_step: float = 0.05,
    baseline_range: tuple[int, int] = (4, 7),
    metric_configs: dict[str, dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """
    自动遍历参数组合，寻找最优 EWMA 参数

    Args:
        metric_data: 指标时序数据
        lambda_range: lambda 参数范围
        lambda_step: lambda 遍历步长
        baseline_range: 基线季度数范围

    Returns:
        最优参数组合及评分详情
    """
    results = []

    # 遍历 lambda 值
    lambda_values = []
    current_lambda = lambda_range[0]
    while current_lambda <= lambda_range[1] + 1e-9:
        lambda_values.append(round(current_lambda, 2))
        current_lambda += lambda_step

    # 遍历基线季度数
    baseline_values = list(range(baseline_range[0], baseline_range[1] + 1))

    print("开始参数自动优化...")
    print(f"  lambda 范围: {lambda_range[0]} - {lambda_range[1]} (步长 {lambda_step})")
    print(f"  基线季度数: {baseline_range[0]} - {baseline_range[1]}")
    print(f"  共 {len(lambda_values)} × {len(baseline_values)} = {len(lambda_values) * len(baseline_values)} 种组合")
    print()

    for lambda_ in lambda_values:
        for baseline_seasons in baseline_values:
            # 计算稳定性评分
            stability_score = calculate_stability_score(metric_data, lambda_, baseline_seasons)
            hit_rate = calculate_baseline_hit_rate(metric_data, lambda_, baseline_seasons)

            results.append({
                "lambda": lambda_,
                "baseline_seasons": baseline_seasons,
                "stability_score": round(stability_score, 4),
                "hit_rate": round(hit_rate, 4),
            })

    # 按稳定性评分降序排列
    results.sort(key=lambda x: x["stability_score"], reverse=True)

    # 获取最优参数
    best = results[0]

    print("参数优化完成！")
    print(f"  最优 lambda: {best['lambda']}")
    print(f"  最优基线季度数: {best['baseline_seasons']}")
    print(f"  最优稳定性评分: {best['stability_score']}")
    print(f"  基线命中率: {best['hit_rate'] * 100:.1f}%")
    print()
    print("Top 5 参数组合:")
    for i, r in enumerate(results[:5], 1):
        print(f"  {i}. lambda={r['lambda']}, baseline={r['baseline_seasons']}, score={r['stability_score']}, hit_rate={r['hit_rate'] * 100:.1f}%")

    return {
        "optimal_lambda": best["lambda"],
        "optimal_baseline_seasons": best["baseline_seasons"],
        "optimal_stability_score": best["stability_score"],
        "optimal_hit_rate": best["hit_rate"],
        "all_results": results,
        "lambda_range": {"min": lambda_range[0], "max": lambda_range[1], "step": lambda_step},
        "baseline_range": {"min": baseline_range[0], "max": baseline_range[1]},
    }


def main():
    parser = argparse.ArgumentParser(description="EWMA 控制图分析")
    parser.add_argument("--data", type=str, default="data/metric_data.json", help="指标数据文件路径")
    parser.add_argument("--lambda", type=float, default=0.3, dest="lambda_", help="EWMA 平滑系数")
    parser.add_argument("--baseline-seasons", type=int, default=6, help="用于训练基线的季度数")
    parser.add_argument("--output", type=str, default="data/ewma_results.json", help="输出文件路径")
    parser.add_argument("--config", type=str, default=None, help="指标配置文件路径 (YAML)")
    parser.add_argument("--auto-tune", action="store_true", help="启用参数自动优化")
    parser.add_argument("--auto-tune-output", type=str, default="data/optimal_params.json", help="最优参数输出文件路径")
    args = parser.parse_args()

    # 加载指标配置
    metric_configs = None
    if args.config:
        metric_configs = load_metrics_from_yaml(args.config)
        print(f"已从配置文件加载指标元数据: {args.config}")
        print(f"  加载指标数: {len(metric_configs)}")

    # 加载数据
    with open(args.data, "r", encoding="utf-8") as f:
        metric_data = json.load(f)

    # 如果启用了自动调参
    if args.auto_tune:
        print("=" * 60)
        print("EWMA 参数自动优化模式")
        print("=" * 60)
        optimal_params = auto_tune_parameters(
            metric_data,
            lambda_range=(0.1, 0.5),
            lambda_step=0.05,
            baseline_range=(4, 7),
            metric_configs=metric_configs,
        )

        # 保存最优参数
        auto_tune_output_path = Path(args.auto_tune_output)
        auto_tune_output_path.parent.mkdir(parents=True, exist_ok=True)
        with open(auto_tune_output_path, "w", encoding="utf-8") as f:
            json.dump(optimal_params, f, ensure_ascii=False, indent=2)
        print()
        print(f"最优参数已保存到: {auto_tune_output_path}")

        # 使用最优参数运行分析
        print()
        print("=" * 60)
        print(f"使用最优参数运行分析 (lambda={optimal_params['optimal_lambda']}, baseline_seasons={optimal_params['optimal_baseline_seasons']})")
        print("=" * 60)
        results = process_metrics(
            metric_data,
            lambda_=optimal_params["optimal_lambda"],
            baseline_seasons=optimal_params["optimal_baseline_seasons"],
            metric_configs=metric_configs,
        )
    else:
        # 处理
        results = process_metrics(metric_data, lambda_=args.lambda_, baseline_seasons=args.baseline_seasons, metric_configs=metric_configs)

    # 保存结果
    output_path = Path(args.output)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=2)
    print(f"EWMA 分析结果已保存到: {output_path}")

    # 打印摘要
    total_current = sum(len(r["current_values"]) for r in results["metric_results"])
    within_bounds = sum(
        sum(1 for v in r["current_values"] if v["is_within_bounds"])
        for r in results["metric_results"]
    )
    print(f"\n分析摘要:")
    print(f"  指标数: {len(results['metric_results'])}")
    print(f"  当前季度记录数: {total_current}")
    print(f"  基线内: {within_bounds} ({within_bounds/total_current*100:.1f}%)" if total_current > 0 else "  基线内: 0")


if __name__ == "__main__":
    main()
