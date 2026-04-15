"""
数据导入模块

支持从 CSV 和 Excel 文件导入指标数据和叙述数据，转换为标准 JSON 格式。
"""

import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any, Optional

import pandas as pd


# CSV/Excel 列名映射（支持多种常见列名）
METRIC_COLUMN_MAPPING = {
    "metric_id": ["metric_id", "指标ID", "指标代码", "code", "id"],
    "metric_name": ["metric_name", "指标名称", "name", "指标"],
    "hospital_id": ["hospital_id", "医院ID", "医院代码"],
    "hospital_name": ["hospital_name", "医院名称", "医院"],
    "season": ["season", "季度", "统计季度", "period", "date"],
    "value": ["value", "指标值", "数值", "result", "val"],
    "unit": ["unit", "单位", "unit"],
    "target": ["target", "目标值", "目标"],
    "upper_limit": ["upper_limit", "上限", "upper", "max"],
    "lower_limit": ["lower_limit", "下限", "lower", "min"],
}

NARRATIVE_COLUMN_MAPPING = {
    "metric_id": ["metric_id", "指标ID", "指标代码", "code", "id"],
    "metric_name": ["metric_name", "指标名称", "name", "指标"],
    "hospital_id": ["hospital_id", "医院ID", "医院代码"],
    "hospital_name": ["hospital_name", "医院名称", "医院"],
    "season": ["season", "季度", "统计季度", "period", "date"],
    "narrative": ["narrative", "叙述", "文本", "text", "description", "内容"],
}


def _find_column(df: pd.DataFrame, field_name: str, mapping: dict[str, list[str]]) -> Optional[str]:
    """根据映射找到 DataFrame 中对应的列名"""
    candidate_names = mapping.get(field_name, [field_name])
    for col in df.columns:
        col_lower = col.lower().strip()
        for candidate in candidate_names:
            if candidate.lower() == col_lower or col_lower == candidate.lower():
                return col
    return None


def _parse_season(value: Any) -> Optional[str]:
    """尝试解析季度值，返回 YYYYQN 格式"""
    if pd.isna(value):
        return None
    s = str(value).strip()

    # 直接匹配 YYYYQN 格式
    if re.match(r"^\d{4}Q[1-4]$", s):
        return s

    # 匹配 YYYY/M 格式（如 2024/3 -> 2024Q3）
    m = re.match(r"^(\d{4})[/-](\d{1,2})$", s)
    if m:
        year, month = int(m.group(1)), int(m.group(2))
        quarter = (month - 1) // 3 + 1
        if 1 <= quarter <= 4:
            return f"{year}Q{quarter}"

    # 匹配 YYYYQQ 格式（如 20241 -> 2024Q1）
    m = re.match(r"^(\d{4})(\d)$", s)
    if m:
        year, q = int(m.group(1)), int(m.group(2))
        if 1 <= q <= 4:
            return f"{year}Q{q}"

    return None


def _to_bool(value: Any) -> bool:
    """转换值为布尔类型"""
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return bool(value)
    s = str(value).strip().lower()
    return s in ("true", "yes", "1", "是", "有", "y")


def read_csv_with_validation(
    file_path: str,
    data_type: str = "metric",  # "metric" or "narrative"
    hospital_id: str = "default",
    hospital_name: str = "导入数据",
) -> tuple[dict[str, Any], list[str]]:
    """
    从 CSV 文件读取数据并转换为标准 JSON 结构

    Args:
        file_path: CSV 文件路径
        data_type: 数据类型 ("metric" 或 "narrative")
        hospital_id: 默认医院 ID（CSV 中无此字段时使用）
        hospital_name: 默认医院名称

    Returns:
        (转换后的 JSON 数据, 警告信息列表)
    """
    warnings = []

    try:
        # 尝试不同编码
        for encoding in ["utf-8", "gbk", "gb2312", "utf-8-sig"]:
            try:
                df = pd.read_csv(file_path, encoding=encoding)
                break
            except UnicodeDecodeError:
                continue
        else:
            raise ValueError(f"无法使用任何编码读取文件: {file_path}")
    except Exception as e:
        raise ValueError(f"读取 CSV 文件失败: {e}")

    if df.empty:
        raise ValueError("CSV 文件为空")

    # 去除空白列
    df = df.dropna(axis=1, how="all")

    # 标准化列名（去除首尾空格）
    df.columns = [col.strip() for col in df.columns]

    mapping = METRIC_COLUMN_MAPPING if data_type == "metric" else NARRATIVE_COLUMN_MAPPING

    # 查找必填字段
    required_fields = ["season", "value"] if data_type == "metric" else ["season", "narrative"]
    for field in required_fields:
        col = _find_column(df, field, mapping)
        if col is None:
            raise ValueError(f"CSV 缺少必填列: {field}")

    # 转换每行数据
    records = []
    season_col = _find_column(df, "season", mapping)

    for idx, row in df.iterrows():
        record = {}

        # 处理 metric_id
        col = _find_column(df, "metric_id", mapping)
        if col and not pd.isna(row[col]):
            record["metric_id"] = str(row[col]).strip()

        # 处理 metric_name
        col = _find_column(df, "metric_name", mapping)
        if col and not pd.isna(row[col]):
            record["metric_name"] = str(row[col]).strip()
        elif "metric_id" in record:
            record["metric_name"] = record["metric_id"]

        # 处理 hospital_id
        col = _find_column(df, "hospital_id", mapping)
        if col and not pd.isna(row[col]):
            record["hospital_id"] = str(row[col]).strip()
        else:
            record["hospital_id"] = hospital_id

        # 处理 hospital_name
        col = _find_column(df, "hospital_name", mapping)
        if col and not pd.isna(row[col]):
            record["hospital_name"] = str(row[col]).strip()
        else:
            record["hospital_name"] = hospital_name

        # 处理 season
        season_val = _parse_season(row[season_col])
        if season_val:
            record["season"] = season_val
        else:
            warnings.append(f"第 {idx + 2} 行季度格式无法解析: {row[season_col]}，已跳过")
            continue

        if data_type == "metric":
            # 处理 value
            val_col = _find_column(df, "value", mapping)
            if val_col and not pd.isna(row[val_col]):
                try:
                    record["value"] = float(row[val_col])
                except (ValueError, TypeError):
                    warnings.append(f"第 {idx + 2} 行指标值无法解析: {row[val_col]}，已跳过")
                    continue
            else:
                warnings.append(f"第 {idx + 2} 行缺少指标值，已跳过")
                continue

            # 处理 unit
            col = _find_column(df, "unit", mapping)
            if col and not pd.isna(row[col]):
                record["unit"] = str(row[col]).strip()
            else:
                record["unit"] = "%"

            # 处理 target
            col = _find_column(df, "target", mapping)
            if col and not pd.isna(row[col]):
                try:
                    record["target"] = float(row[col])
                except (ValueError, TypeError):
                    pass

            # 处理 upper_limit
            col = _find_column(df, "upper_limit", mapping)
            if col and not pd.isna(row[col]):
                try:
                    record["upper_limit"] = float(row[col])
                except (ValueError, TypeError):
                    pass

            # 处理 lower_limit
            col = _find_column(df, "lower_limit", mapping)
            if col and not pd.isna(row[col]):
                try:
                    record["lower_limit"] = float(row[col])
                except (ValueError, TypeError):
                    pass

        else:  # narrative
            # 处理 narrative
            col = _find_column(df, "narrative", mapping)
            if col and not pd.isna(row[col]):
                record["narrative"] = str(row[col]).strip()
            else:
                warnings.append(f"第 {idx + 2} 行缺少叙述内容，已跳过")
                continue

        records.append(record)

    if not records:
        raise ValueError("没有有效的记录")

    # 构建标准 JSON 结构
    if data_type == "metric":
        result = {
            "generated_at": datetime.now().isoformat(),
            "seasons": sorted(list(set(r["season"] for r in records))),
            "num_hospitals": len(set(r["hospital_id"] for r in records)),
            "hospitals": list(set(r["hospital_name"] for r in records)),
            "metrics": records,
        }
    else:
        result = {
            "generated_at": datetime.now().isoformat(),
            "contradiction_rate": 0.0,
            "narratives": records,
        }

    return result, warnings


def read_excel_with_validation(
    file_path: str,
    data_type: str = "metric",
    sheet_name: Optional[str] = None,
    hospital_id: str = "default",
    hospital_name: str = "导入数据",
) -> tuple[dict[str, Any], list[str]]:
    """
    从 Excel 文件读取数据并转换为标准 JSON 结构

    Args:
        file_path: Excel 文件路径
        data_type: 数据类型 ("metric" 或 "narrative")
        sheet_name: 工作表名称（默认第一个）
        hospital_id: 默认医院 ID
        hospital_name: 默认医院名称

    Returns:
        (转换后的 JSON 数据, 警告信息列表)
    """
    warnings = []

    try:
        if sheet_name:
            df = pd.read_excel(file_path, sheet_name=sheet_name, engine="openpyxl")
        else:
            # 读取第一个工作表
            df = pd.read_excel(file_path, sheet_name=0, engine="openpyxl")
    except Exception as e:
        raise ValueError(f"读取 Excel 文件失败: {e}")

    if df.empty:
        raise ValueError("Excel 文件为空")

    # 去除空白列
    df = df.dropna(axis=1, how="all")

    # 标准化列名
    df.columns = [col.strip() if isinstance(col, str) else str(col) for col in df.columns]

    mapping = METRIC_COLUMN_MAPPING if data_type == "metric" else NARRATIVE_COLUMN_MAPPING

    # 查找必填字段
    required_fields = ["season", "value"] if data_type == "metric" else ["season", "narrative"]
    for field in required_fields:
        col = _find_column(df, field, mapping)
        if col is None:
            raise ValueError(f"Excel 缺少必填列: {field}")

    # 转换每行数据
    records = []
    season_col = _find_column(df, "season", mapping)

    for idx, row in df.iterrows():
        record = {}

        # 处理 metric_id
        col = _find_column(df, "metric_id", mapping)
        if col and not pd.isna(row[col]):
            record["metric_id"] = str(row[col]).strip()

        # 处理 metric_name
        col = _find_column(df, "metric_name", mapping)
        if col and not pd.isna(row[col]):
            record["metric_name"] = str(row[col]).strip()
        elif "metric_id" in record:
            record["metric_name"] = record["metric_id"]

        # 处理 hospital_id
        col = _find_column(df, "hospital_id", mapping)
        if col and not pd.isna(row[col]):
            record["hospital_id"] = str(row[col]).strip()
        else:
            record["hospital_id"] = hospital_id

        # 处理 hospital_name
        col = _find_column(df, "hospital_name", mapping)
        if col and not pd.isna(row[col]):
            record["hospital_name"] = str(row[col]).strip()
        else:
            record["hospital_name"] = hospital_name

        # 处理 season
        season_val = _parse_season(row[season_col])
        if season_val:
            record["season"] = season_val
        else:
            warnings.append(f"第 {idx + 2} 行季度格式无法解析: {row[season_col]}，已跳过")
            continue

        if data_type == "metric":
            # 处理 value
            val_col = _find_column(df, "value", mapping)
            if val_col and not pd.isna(row[val_col]):
                try:
                    record["value"] = float(row[val_col])
                except (ValueError, TypeError):
                    warnings.append(f"第 {idx + 2} 行指标值无法解析: {row[val_col]}，已跳过")
                    continue
            else:
                warnings.append(f"第 {idx + 2} 行缺少指标值，已跳过")
                continue

            # 处理 unit
            col = _find_column(df, "unit", mapping)
            if col and not pd.isna(row[col]):
                record["unit"] = str(row[col]).strip()
            else:
                record["unit"] = "%"

            # 处理 target
            col = _find_column(df, "target", mapping)
            if col and not pd.isna(row[col]):
                try:
                    record["target"] = float(row[col])
                except (ValueError, TypeError):
                    pass

            # 处理 upper_limit
            col = _find_column(df, "upper_limit", mapping)
            if col and not pd.isna(row[col]):
                try:
                    record["upper_limit"] = float(row[col])
                except (ValueError, TypeError):
                    pass

            # 处理 lower_limit
            col = _find_column(df, "lower_limit", mapping)
            if col and not pd.isna(row[col]):
                try:
                    record["lower_limit"] = float(row[col])
                except (ValueError, TypeError):
                    pass

        else:  # narrative
            # 处理 narrative
            col = _find_column(df, "narrative", mapping)
            if col and not pd.isna(row[col]):
                record["narrative"] = str(row[col]).strip()
            else:
                warnings.append(f"第 {idx + 2} 行缺少叙述内容，已跳过")
                continue

        records.append(record)

    if not records:
        raise ValueError("没有有效的记录")

    # 构建标准 JSON 结构
    if data_type == "metric":
        result = {
            "generated_at": datetime.now().isoformat(),
            "seasons": sorted(list(set(r["season"] for r in records))),
            "num_hospitals": len(set(r["hospital_id"] for r in records)),
            "hospitals": list(set(r["hospital_name"] for r in records)),
            "metrics": records,
        }
    else:
        result = {
            "generated_at": datetime.now().isoformat(),
            "contradiction_rate": 0.0,
            "narratives": records,
        }

    return result, warnings


def convert_to_metric_json(
    csv_path: Optional[str] = None,
    excel_path: Optional[str] = None,
    data_type: str = "metric",
    hospital_id: str = "default",
    hospital_name: str = "导入数据",
    output_path: Optional[str] = None,
) -> dict[str, Any]:
    """
    将 CSV 或 Excel 文件转换为标准 JSON 格式

    Args:
        csv_path: CSV 文件路径
        excel_path: Excel 文件路径
        data_type: 数据类型 ("metric" 或 "narrative")
        hospital_id: 默认医院 ID
        hospital_name: 默认医院名称
        output_path: 输出 JSON 文件路径（可选）

    Returns:
        转换后的 JSON 数据
    """
    if csv_path:
        result, warnings = read_csv_with_validation(
            csv_path, data_type=data_type,
            hospital_id=hospital_id, hospital_name=hospital_name
        )
    elif excel_path:
        result, warnings = read_excel_with_validation(
            excel_path, data_type=data_type,
            hospital_id=hospital_id, hospital_name=hospital_name
        )
    else:
        raise ValueError("必须指定 csv_path 或 excel_path")

    # 输出警告
    if warnings:
        print(f"警告 ({len(warnings)} 条):")
        for w in warnings[:10]:
            print(f"  - {w}")
        if len(warnings) > 10:
            print(f"  ... 还有 {len(warnings) - 10} 条警告")

    # 保存到文件
    if output_path:
        with open(output_path, "w", encoding="utf-8") as f:
            json.dump(result, f, ensure_ascii=False, indent=2)
        print(f"已导出到: {output_path}")

    return result


def get_import_formats() -> dict[str, list[str]]:
    """
    返回支持的导入格式

    Returns:
        格式信息字典
    """
    return {
        "csv": [".csv"],
        "excel": [".xlsx", ".xls"],
    }


def auto_detect_format(file_path: str) -> str:
    """
    自动检测文件格式

    Args:
        file_path: 文件路径

    Returns:
        "csv" 或 "excel" 或 "json"
    """
    ext = Path(file_path).suffix.lower()
    if ext in [".csv"]:
        return "csv"
    elif ext in [".xlsx", ".xls"]:
        return "excel"
    elif ext == ".json":
        return "json"
    else:
        raise ValueError(f"不支持的文件格式: {ext}")


def import_file_with_auto_detect(
    file_path: str,
    data_type: str = "metric",
    hospital_id: str = "default",
    hospital_name: str = "导入数据",
    output_path: Optional[str] = None,
) -> tuple[dict[str, Any], list[str]]:
    """
    自动检测文件格式并导入

    Args:
        file_path: 文件路径
        data_type: 数据类型 ("metric" 或 "narrative")
        hospital_id: 默认医院 ID
        hospital_name: 默认医院名称
        output_path: 输出 JSON 文件路径

    Returns:
        (转换后的 JSON 数据, 警告信息列表)
    """
    file_format = auto_detect_format(file_path)

    if file_format == "json":
        # 直接读取 JSON 文件
        with open(file_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data, []

    elif file_format == "csv":
        return read_csv_with_validation(
            file_path, data_type=data_type,
            hospital_id=hospital_id, hospital_name=hospital_name
        )

    elif file_format == "excel":
        return read_excel_with_validation(
            file_path, data_type=data_type,
            hospital_id=hospital_id, hospital_name=hospital_name
        )

    else:
        raise ValueError(f"不支持的文件格式: {file_format}")


def main():
    import argparse

    parser = argparse.ArgumentParser(description="数据导入工具：CSV/Excel 转 JSON")
    parser.add_argument("file", help="输入文件路径（CSV/Excel/JSON）")
    parser.add_argument(
        "--type",
        "-t",
        choices=["metric", "narrative"],
        default="metric",
        help="数据类型（默认: metric）",
    )
    parser.add_argument(
        "--output",
        "-o",
        help="输出 JSON 文件路径（默认: stdout）",
    )
    parser.add_argument(
        "--hospital-id",
        default="default",
        help="默认医院 ID（默认: default）",
    )
    parser.add_argument(
        "--hospital-name",
        default="导入数据",
        help="默认医院名称（默认: 导入数据）",
    )

    args = parser.parse_args()

    result, warnings = import_file_with_auto_detect(
        args.file,
        data_type=args.type,
        hospital_id=args.hospital_id,
        hospital_name=args.hospital_name,
        output_path=args.output,
    )

    if not args.output:
        print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
