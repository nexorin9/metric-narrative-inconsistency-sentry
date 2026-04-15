"""
数据校验模块

在数据加载入口添加数据校验：检查 JSON 格式、必填字段缺失、数值类型错误、
季度时间线断裂等常见问题，输出友好错误提示而非崩溃。
"""

import json
import re
from dataclasses import dataclass, field
from typing import Any


@dataclass
class ValidationError:
    """校验错误"""
    error_type: str  # 错误类型标识
    message: str     # 友好错误消息
    field_path: str  # 字段路径
    value: Any = None  # 实际值（可选）

    def __str__(self) -> str:
        if self.value is not None:
            return f"[{self.error_type}] {self.field_path}: {self.message} (实际值: {self.value!r})"
        return f"[{self.error_type}] {self.field_path}: {self.message}"


@dataclass
class ValidationResult:
    """校验结果"""
    valid: bool
    errors: list[ValidationError] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def add_error(self, error_type: str, message: str, field_path: str, value: Any = None) -> None:
        self.errors.append(ValidationError(error_type, message, field_path, value))
        self.valid = False

    def add_warning(self, message: str) -> None:
        self.warnings.append(message)


def validate_metric_record(record: dict, index: int) -> list[ValidationError]:
    """
    校验单条指标记录

    Args:
        record: 指标记录
        index: 记录索引

    Returns:
        错误列表
    """
    errors = []
    prefix = f"metrics[{index}]"

    # 必填字段
    required_fields = [
        ("metric_id", str),
        ("metric_name", str),
        ("season", str),
        ("value", (int, float)),
        ("unit", str),
    ]

    for field_name, expected_type in required_fields:
        if field_name not in record:
            errors.append(ValidationError(
                "MISSING_FIELD",
                f"缺少必填字段 '{field_name}'",
                f"{prefix}.{field_name}",
                None
            ))
        elif not isinstance(record[field_name], expected_type):
            actual_type = type(record[field_name]).__name__
            expected_type_name = expected_type.__name__ if isinstance(expected_type, type) else str(expected_type)
            errors.append(ValidationError(
                "TYPE_MISMATCH",
                f"字段类型错误，期望 {expected_type_name}，实际 {actual_type}",
                f"{prefix}.{field_name}",
                record[field_name]
            ))

    # 数值字段范围校验
    if "value" in record and isinstance(record["value"], (int, float)):
        if record["value"] < 0:
            errors.append(ValidationError(
                "INVALID_VALUE",
                f"指标值不能为负数",
                f"{prefix}.value",
                record["value"]
            ))

    # 季度格式校验 (YYYYQN)
    if "season" in record:
        season_pattern = r"^\d{4}Q[1-4]$"
        if not re.match(season_pattern, record["season"]):
            errors.append(ValidationError(
                "INVALID_FORMAT",
                f"季度格式错误，期望 YYYYQN (如 2024Q1)，实际",
                f"{prefix}.season",
                record["season"]
            ))

    return errors


def validate_narrative_record(record: dict, index: int) -> list[ValidationError]:
    """
    校验单条叙述记录

    Args:
        record: 叙述记录
        index: 记录索引

    Returns:
        错误列表
    """
    errors = []
    prefix = f"narratives[{index}]"

    # 必填字段
    required_fields = [
        ("metric_id", str),
        ("metric_name", str),
        ("season", str),
        ("narrative", str),
    ]

    for field_name, expected_type in required_fields:
        if field_name not in record:
            errors.append(ValidationError(
                "MISSING_FIELD",
                f"缺少必填字段 '{field_name}'",
                f"{prefix}.{field_name}",
                None
            ))
        elif not isinstance(record[field_name], expected_type):
            actual_type = type(record[field_name]).__name__
            expected_type_name = expected_type.__name__ if isinstance(expected_type, type) else str(expected_type)
            errors.append(ValidationError(
                "TYPE_MISMATCH",
                f"字段类型错误，期望 {expected_type_name}，实际 {actual_type}",
                f"{prefix}.{field_name}",
                record[field_name]
            ))

    # 季度格式校验
    if "season" in record:
        season_pattern = r"^\d{4}Q[1-4]$"
        if not re.match(season_pattern, record["season"]):
            errors.append(ValidationError(
                "INVALID_FORMAT",
                f"季度格式错误，期望 YYYYQN (如 2024Q1)，实际",
                f"{prefix}.season",
                record["season"]
            ))

    return errors


def validate_metric_data(data: dict[str, Any]) -> ValidationResult:
    """
    校验指标时序数据

    Args:
        data: 指标数据字典

    Returns:
        校验结果
    """
    result = ValidationResult(valid=True)

    # 1. 检查 JSON 结构
    if "metrics" not in data:
        result.add_error("MISSING_FIELD", "缺少 'metrics' 字段", "root", None)
        return result

    metrics = data["metrics"]
    if not isinstance(metrics, list):
        result.add_error("TYPE_MISMATCH", "'metrics' 必须是数组", "metrics", type(metrics).__name__)
        return result

    if len(metrics) == 0:
        result.add_warning("指标数据为空")
        return result

    # 2. 逐条校验指标记录
    all_errors = []
    for idx, record in enumerate(metrics):
        if not isinstance(record, dict):
            result.add_error(
                "TYPE_MISMATCH",
                f"第 {idx} 条记录必须是对象",
                f"metrics[{idx}]",
                type(record).__name__
            )
            continue
        errors = validate_metric_record(record, idx)
        all_errors.extend(errors)

    # 3. 检测重复记录
    seen_keys: set[tuple] = set()
    duplicates: list[tuple] = []
    for idx, record in enumerate(metrics):
        if not isinstance(record, dict):
            continue
        key = (
            record.get("hospital_id", "default"),
            record.get("metric_id", ""),
            record.get("season", "")
        )
        if key in seen_keys:
            duplicates.append((idx, key))
        seen_keys.add(key)

    for idx, key in duplicates:
        result.add_error(
            "DUPLICATE_RECORD",
            f"存在重复记录: hospital={key[0]}, metric={key[1]}, season={key[2]}",
            f"metrics[{idx}]",
            key
        )

    # 4. 检测季度时间线断裂
    metrics_by_key: dict[tuple, list] = {}
    for idx, record in enumerate(metrics):
        if not isinstance(record, dict):
            continue
        key = (record.get("hospital_id", "default"), record.get("metric_id", ""))
        if key not in metrics_by_key:
            metrics_by_key[key] = []
        metrics_by_key[key].append((idx, record.get("season", "")))

    for key, records in metrics_by_key.items():
        seasons = [r[1] for r in records if r[1]]
        if len(seasons) < 2:
            continue

        # 解析季度并排序
        def parse_season(s: str) -> tuple[int, int]:
            match = re.match(r"(\d{4})Q(\d)", s)
            if match:
                return (int(match.group(1)), int(match.group(2)))
            return (9999, 0)

        seasons_sorted = sorted(seasons, key=parse_season)

        # 检查是否有缺失的季度
        for i in range(len(seasons_sorted) - 1):
            y1, q1 = parse_season(seasons_sorted[i])
            y2, q2 = parse_season(seasons_sorted[i + 1])

            # 计算预期下一个季度
            if q1 < 4:
                expected_y, expected_q = y1, q1 + 1
            else:
                expected_y, expected_q = y1 + 1, 1

            if (y2, q2) != (expected_y, expected_q):
                # 找到对应的记录索引
                record_idx = None
                for ridx, seas in records:
                    if seas == seasons_sorted[i + 1]:
                        record_idx = ridx
                        break
                if record_idx is not None:
                    result.add_warning(
                        f"指标 {key[1]} (医院 {key[0]}): 季度 {seasons_sorted[i]} 到 {seasons_sorted[i+1]} 之间可能存在时间线断裂 "
                        f"(期望 {expected_y}Q{expected_q}，实际 {y2}Q{q2})"
                    )

    for err in all_errors:
        result.errors.append(err)
        result.valid = False

    return result


def validate_narrative_data(data: dict[str, Any]) -> ValidationResult:
    """
    校验叙述数据

    Args:
        data: 叙述数据字典

    Returns:
        校验结果
    """
    result = ValidationResult(valid=True)

    # 1. 检查 JSON 结构
    if "narratives" not in data:
        result.add_error("MISSING_FIELD", "缺少 'narratives' 字段", "root", None)
        return result

    narratives = data["narratives"]
    if not isinstance(narratives, list):
        result.add_error("TYPE_MISMATCH", "'narratives' 必须是数组", "narratives", type(narratives).__name__)
        return result

    if len(narratives) == 0:
        result.add_warning("叙述数据为空")
        return result

    # 2. 逐条校验叙述记录
    all_errors = []
    for idx, record in enumerate(narratives):
        if not isinstance(record, dict):
            result.add_error(
                "TYPE_MISMATCH",
                f"第 {idx} 条记录必须是对象",
                f"narratives[{idx}]",
                type(record).__name__
            )
            continue
        errors = validate_narrative_record(record, idx)
        all_errors.extend(errors)

    # 3. 检测重复记录
    seen_keys: set[tuple] = set()
    duplicates: list[tuple] = []
    for idx, record in enumerate(narratives):
        if not isinstance(record, dict):
            continue
        key = (
            record.get("hospital_id", "default"),
            record.get("metric_id", ""),
            record.get("season", "")
        )
        if key in seen_keys:
            duplicates.append((idx, key))
        seen_keys.add(key)

    for idx, key in duplicates:
        result.add_error(
            "DUPLICATE_RECORD",
            f"存在重复记录: hospital={key[0]}, metric={key[1]}, season={key[2]}",
            f"narratives[{idx}]",
            key
        )

    for err in all_errors:
        result.errors.append(err)
        result.valid = False

    return result


def validate_ewma_results(data: dict[str, Any]) -> ValidationResult:
    """
    校验 EWMA 分析结果

    Args:
        data: EWMA 结果字典

    Returns:
        校验结果
    """
    result = ValidationResult(valid=True)

    # 1. 检查 JSON 结构
    if "metric_results" not in data:
        result.add_error("MISSING_FIELD", "缺少 'metric_results' 字段", "root", None)
        return result

    metric_results = data["metric_results"]
    if not isinstance(metric_results, list):
        result.add_error("TYPE_MISMATCH", "'metric_results' 必须是数组", "metric_results", type(metric_results).__name__)
        return result

    if len(metric_results) == 0:
        result.add_warning("EWMA 分析结果为空")
        return result

    # 2. 校验每个指标的结果
    for idx, mr in enumerate(metric_results):
        prefix = f"metric_results[{idx}]"

        if not isinstance(mr, dict):
            result.add_error(
                "TYPE_MISMATCH",
                f"第 {idx} 条记录必须是对象",
                prefix,
                type(mr).__name__
            )
            continue

        # 必填字段
        required_fields = ["metric_id", "metric_name", "baseline", "current_values"]
        for field_name in required_fields:
            if field_name not in mr:
                result.add_error(
                    "MISSING_FIELD",
                    f"缺少必填字段 '{field_name}'",
                    f"{prefix}.{field_name}",
                    None
                )

        # 校验 baseline
        if "baseline" in mr and isinstance(mr["baseline"], dict):
            baseline = mr["baseline"]
            for field in ["ucl", "lcl", "cl"]:
                if field in baseline and not isinstance(baseline[field], (int, float)):
                    result.add_error(
                        "TYPE_MISMATCH",
                        f"baseline.{field} 必须是数值",
                        f"{prefix}.baseline.{field}",
                        baseline[field]
                    )

        # 校验 current_values
        if "current_values" in mr:
            if not isinstance(mr["current_values"], list):
                result.add_error(
                    "TYPE_MISMATCH",
                    f"current_values 必须是数组",
                    f"{prefix}.current_values",
                    type(mr["current_values"]).__name__
                )
            else:
                for cidx, cv in enumerate(mr["current_values"]):
                    if not isinstance(cv, dict):
                        result.add_error(
                            "TYPE_MISMATCH",
                            f"第 {cidx} 条 current_values 必须是对象",
                            f"{prefix}.current_values[{cidx}]",
                            type(cv).__name__
                        )
                        continue

                    # 检查必填字段
                    for field in ["season", "value", "is_within_bounds"]:
                        if field not in cv:
                            result.add_error(
                                "MISSING_FIELD",
                                f"缺少必填字段 '{field}'",
                                f"{prefix}.current_values[{cidx}].{field}",
                                None
                            )

    return result


def validate_json_file(file_path: str) -> ValidationResult:
    """
    校验 JSON 文件格式和基本结构

    Args:
        file_path: 文件路径

    Returns:
        校验结果
    """
    result = ValidationResult(valid=True)

    try:
        with open(file_path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except json.JSONDecodeError as e:
        result.add_error("INVALID_JSON", f"JSON 格式错误: {e.msg}", "root", None)
        return result
    except FileNotFoundError:
        result.add_error("FILE_NOT_FOUND", f"文件不存在: {file_path}", "root", None)
        return result
    except Exception as e:
        result.add_error("READ_ERROR", f"读取文件失败: {str(e)}", "root", None)
        return result

    # 根据文件名判断数据类型并校验
    file_name = file_path.lower()
    if "metric" in file_name and "narrative" not in file_name:
        metric_result = validate_metric_data(data)
        result.valid = metric_result.valid
        result.errors.extend(metric_result.errors)
        result.warnings.extend(metric_result.warnings)
    elif "narrative" in file_name:
        narrative_result = validate_narrative_data(data)
        result.valid = narrative_result.valid
        result.errors.extend(narrative_result.errors)
        result.warnings.extend(narrative_result.warnings)
    elif "ewma" in file_name:
        ewma_result = validate_ewma_results(data)
        result.valid = ewma_result.valid
        result.errors.extend(ewma_result.errors)
        result.warnings.extend(ewma_result.warnings)

    return result


def format_validation_report(result: ValidationResult) -> str:
    """
    格式化校验报告

    Args:
        result: 校验结果

    Returns:
        格式化的报告字符串
    """
    lines = []

    if result.valid and not result.warnings:
        lines.append("✅ 校验通过")
        return "\n".join(lines)

    if result.errors:
        lines.append(f"❌ 校验失败，发现 {len(result.errors)} 个错误:")
        for err in result.errors:
            lines.append(f"   {err}")

    if result.warnings:
        lines.append(f"\n⚠️  警告 ({len(result.warnings)} 条):")
        for warn in result.warnings:
            lines.append(f"   - {warn}")

    return "\n".join(lines)


def validate_with_exit(file_path: str, exit_on_error: bool = True) -> bool:
    """
    校验文件并在错误时退出

    Args:
        file_path: 文件路径
        exit_on_error: 是否在发现错误时退出

    Returns:
        是否校验通过
    """
    result = validate_json_file(file_path)
    print(f"\n校验文件: {file_path}")
    print(format_validation_report(result))

    if not result.valid and exit_on_error:
        import sys
        print("\n校验失败，请修复上述错误后重试。")
        sys.exit(1)

    return result.valid


if __name__ == "__main__":
    import sys
    import argparse

    parser = argparse.ArgumentParser(description="数据校验工具")
    parser.add_argument("file", help="要校验的 JSON 文件路径")
    parser.add_argument("--warn-only", action="store_true", help="仅警告，不退出")
    args = parser.parse_args()

    result = validate_json_file(args.file)
    print(format_validation_report(result))

    if not result.valid and not args.warn_only:
        sys.exit(1)
