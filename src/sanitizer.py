"""
敏感信息脱敏模块

自动识别并脱敏医院名称、科室名称、患者ID等敏感字段，
支持自定义脱敏规则，确保模拟数据不泄露真实敏感信息。
"""

import re
import json
from typing import Any


# 敏感字段识别规则（正则匹配）
SENSITIVE_FIELD_PATTERNS = {
    "hospital_name": [
        # 匹配"XX医院"格式（但不匹配"医院1"这类泛化名称）
        r"[^医院\s]{2,10}医院",
        # 匹配"XX医学院附属医院"格式
        r"[^医院\s]{2,10}医学院附属[^医院\s]{2,10}医院",
        # 匹配"XX市中心医院"格式
        r"[^医院\s]{2,6}市中心医院",
        # 匹配"XX省/市/区县人民医院"
        r"[^\s]{2,6}(省|市|县|区)人民医院",
    ],
    "department_name": [
        # 匹配科室名称（以"科"、"部"、"室"结尾）
        r"[^\s]{2,6}(科|部|室|中心)",
        # 匹配"XX内科"、"XX外科"等
        r"[^\s]{2,4}(内科|外科|妇科|儿科|骨科|神经科|心内科|呼吸科|消化科|肿瘤科)",
    ],
    "patient_id": [
        # 匹配患者ID格式（字母+数字组合，常见格式）
        r"[A-Z]{1,3}[0-9]{8,12}",
        # 匹配身份证号格式
        r"[0-9]{17}[0-9X]",
        # 匹配住院号格式
        r"住院号[：:]?\s*[A-Z0-9]{6,12}",
        # 匹配门诊号格式
        r"门诊号[：:]?\s*[A-Z0-9]{6,12}",
    ],
    "doctor_name": [
        # 匹配"XX医生"、"XX医师"格式
        r"[^\s]{2,4}医生",
        r"[^\s]{2,4}医师",
        # 匹配"XX主任"、"XX主治"格式
        r"[^\s]{2,4}主任",
        r"[^\s]{2,4}主治",
    ],
    "phone_number": [
        # 匹配手机号格式
        r"1[3-9][0-9]{9}",
        # 匹配固定电话格式
        r"0[0-9]{2,3}-?[0-9]{7,8}",
    ],
    "address": [
        # 匹配地址（以省/市/区/县开头）
        r"[^\s]{2,6}(省|市|县|区)[^\s]{5,30}路?[^\s]{3,20}号?",
    ],
}

# 默认脱敏替换标签
DEFAULT_REPLACEMENT = "[脱敏]"

# 脱敏规则配置
DEFAULT_SANITIZE_CONFIG = {
    "hospital_name": True,
    "department_name": True,
    "patient_id": True,
    "doctor_name": True,
    "phone_number": True,
    "address": True,
    "replacement": DEFAULT_REPLACEMENT,
}


class Sanitizer:
    """
    敏感信息脱敏器

    支持自定义脱敏规则，可配置哪些字段类型需要脱敏，
    以及脱敏后的替换标签。
    """

    def __init__(self, config: dict[str, Any] | None = None):
        """
        初始化脱敏器

        Args:
            config: 脱敏配置，若为 None 则使用默认配置
        """
        self.config = config or DEFAULT_SANITIZE_CONFIG.copy()
        self.replacement = self.config.get("replacement", DEFAULT_REPLACEMENT)
        # 构建启用的字段类型列表
        self.enabled_fields = [
            field for field, enabled in self.config.items()
            if field != "replacement" and enabled
        ]

    def sanitize_text(self, text: str) -> str:
        """
        对文本进行敏感信息脱敏

        Args:
            text: 原始文本

        Returns:
            脱敏后的文本
        """
        if not text or not isinstance(text, str):
            return text

        result = text
        for field_type in self.enabled_fields:
            patterns = SENSITIVE_FIELD_PATTERNS.get(field_type, [])
            for pattern in patterns:
                # 替换匹配到的敏感信息
                result = re.sub(pattern, self.replacement, result)

        return result

    def sanitize_record(self, record: dict[str, Any]) -> dict[str, Any]:
        """
        对单条记录进行敏感信息脱敏

        Args:
            record: 原始记录字典

        Returns:
            脱敏后的记录
        """
        sanitized = record.copy()

        # 医院名称脱敏
        if "hospital_name" in sanitized and self.config.get("hospital_name", True):
            sanitized["hospital_name"] = self.replacement

        # 指标名称脱敏（一般不脱敏，除非包含特定敏感词）
        # 此处保持不变，因为指标名称通常是通用的

        # 叙述文本脱敏
        if "narrative" in sanitized and isinstance(sanitized["narrative"], str):
            sanitized["narrative"] = self.sanitize_text(sanitized["narrative"])

        if "narrative_excerpt" in sanitized and isinstance(sanitized.get("narrative_excerpt"), str):
            sanitized["narrative_excerpt"] = self.sanitize_text(sanitized["narrative_excerpt"])

        return sanitized

    def sanitize_metric_data(self, metric_data: dict[str, Any]) -> dict[str, Any]:
        """
        对指标时序数据进行脱敏

        Args:
            metric_data: 原始指标数据

        Returns:
            脱敏后的指标数据
        """
        sanitized = metric_data.copy()

        # 脱敏医院名称
        if self.config.get("hospital_name", True):
            # 脱敏 hospitals 列表
            if "hospitals" in sanitized:
                sanitized["hospitals"] = [
                    {"hospital_id": h["hospital_id"], "hospital_name": self.replacement}
                    for h in sanitized["hospitals"]
                ]
            # 脱敏每条记录中的 hospital_name
            if "metrics" in sanitized:
                for record in sanitized["metrics"]:
                    if "hospital_name" in record:
                        record["hospital_name"] = self.replacement

        return sanitized

    def sanitize_narrative_data(self, narrative_data: dict[str, Any]) -> dict[str, Any]:
        """
        对叙述数据进行脱敏

        Args:
            narrative_data: 原始叙述数据

        Returns:
            脱敏后的叙述数据
        """
        sanitized = narrative_data.copy()

        if "narratives" in sanitized:
            sanitized["narratives"] = [
                self.sanitize_record(nar) for nar in sanitized["narratives"]
            ]

        return sanitized

    def sanitize_contradictions(self, contradictions: dict[str, Any]) -> dict[str, Any]:
        """
        对矛盾检测结果进行脱敏

        Args:
            contradictions: 原始矛盾检测结果

        Returns:
            脱敏后的矛盾检测结果
        """
        sanitized = contradictions.copy()

        if "contradictions" in sanitized:
            sanitized["contradictions"] = [
                self.sanitize_record(contr) for contr in sanitized["contradictions"]
            ]

        return sanitized

    def sanitize_dashboard_data(self, dashboard_data: dict[str, Any]) -> dict[str, Any]:
        """
        对看板数据进行脱敏

        Args:
            dashboard_data: 原始看板数据

        Returns:
            脱敏后的看板数据
        """
        sanitized = dashboard_data.copy()

        # 脱敏医院名称
        if self.config.get("hospital_name", True):
            if "hospitals" in sanitized:
                sanitized["hospitals"] = [
                    {"hospital_id": h["hospital_id"], "hospital_name": self.replacement}
                    for h in sanitized["hospitals"]
                ]

        # 脱敏指标数据
        if "metrics" in sanitized:
            for metric in sanitized["metrics"]:
                if "hospital_name" in metric:
                    metric["hospital_name"] = self.replacement

        # 脱敏矛盾列表
        if "all_contradictions" in sanitized:
            sanitized["all_contradictions"] = [
                self.sanitize_record(c) for c in sanitized["all_contradictions"]
            ]

        return sanitized


def create_sanitizer(config_path: str | None = None, **kwargs) -> Sanitizer:
    """
    创建脱敏器（支持从配置文件或关键字参数加载配置）

    Args:
        config_path: 配置文件路径（JSON 格式）
        **kwargs: 直接传入的配置参数

    Returns:
        Sanitizer 实例
    """
    if config_path:
        with open(config_path, "r", encoding="utf-8") as f:
            config = json.load(f)
        return Sanitizer(config)

    return Sanitizer(kwargs if kwargs else None)


def sanitize_text(text: str, **kwargs) -> str:
    """
    快捷函数：对单条文本进行脱敏

    Args:
        text: 原始文本
        **kwargs: 脱敏配置参数

    Returns:
        脱敏后的文本
    """
    sanitizer = Sanitizer(kwargs if kwargs else None)
    return sanitizer.sanitize_text(text)


# CLI 支持
def main():
    import argparse
    import sys

    parser = argparse.ArgumentParser(description="敏感信息脱敏工具")
    parser.add_argument("--input", "-i", required=True, help="输入 JSON 文件路径")
    parser.add_argument("--output", "-o", required=True, help="输出 JSON 文件路径")
    parser.add_argument("--type", "-t", choices=["metric", "narrative", "contradictions", "dashboard"], required=True, help="数据类型")
    parser.add_argument("--config", "-c", default=None, help="脱敏配置文件路径（JSON）")
    parser.add_argument("--replacement", default="[脱敏]", help="脱敏替换标签（默认 [脱敏]）")
    args = parser.parse_args()

    # 加载输入数据
    with open(args.input, "r", encoding="utf-8") as f:
        data = json.load(f)

    # 创建脱敏器
    config = {"replacement": args.replacement}
    if args.config:
        with open(args.config, "r", encoding="utf-8") as f:
            config.update(json.load(f))

    sanitizer = Sanitizer(config)

    # 根据数据类型脱敏
    if args.type == "metric":
        result = sanitizer.sanitize_metric_data(data)
    elif args.type == "narrative":
        result = sanitizer.sanitize_narrative_data(data)
    elif args.type == "contradictions":
        result = sanitizer.sanitize_contradictions(data)
    elif args.type == "dashboard":
        result = sanitizer.sanitize_dashboard_data(data)
    else:
        print(f"未知数据类型: {args.type}", file=sys.stderr)
        sys.exit(1)

    # 保存结果
    with open(args.output, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)

    print(f"脱敏完成: {args.input} -> {args.output}")


if __name__ == "__main__":
    main()
