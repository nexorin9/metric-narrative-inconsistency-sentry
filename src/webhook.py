"""
Webhook 告警推送模块

将矛盾检测结果以 Markdown 格式 POST 到指定 URL（如企业微信/钉钉机器人）。
"""

import json
import time
import logging
from typing import Any, Optional

try:
    import requests

    HAS_REQUESTS = True
except ImportError:
    HAS_REQUESTS = False

from src.contradiction_engine import CONTRADICTION_DESCRIPTIONS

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


def format_markdown_message(
    ewma_results: dict[str, Any],
    contradictions: dict[str, Any],
    lang: str = "zh",
) -> str:
    """
    格式化告警消息为 Markdown 格式

    Args:
        ewma_results: EWMA 分析结果
        contradictions: 矛盾检测结果
        lang: 语言 (zh/en)

    Returns:
        Markdown 格式的告警消息
    """
    total_contr = contradictions.get("total_contradictions", 0)

    if lang == "en":
        title = "🚨 Metric-Narrative Consistency Alert"
        summary = "Contradiction Detection Summary"
        total = "Total Contradictions"
        severity_dist = "Severity Distribution"
        severe = "Severe (score 5)"
        high = "High (score 4)"
        medium = "Medium (score 3)"
        low = "Low (score 2)"
        no_contr = "No contradictions detected ✅"
        ewma_summary = "EWMA Baseline Summary"
        metric_label = "Metric"
        within_label = "Within Baseline"
        out_of_label = "Out of Baseline"
        contr_details = "Contradiction Details"
        metric_col = "Metric"
        season_col = "Season"
        type_col = "Type"
        severity_col = "Severity"
        evidence_col = "Evidence"
    else:
        title = "🚨 上报指标「数字正常叙述异常」告警"
        summary = "矛盾检测摘要"
        total = "矛盾总数"
        severity_dist = "严重程度分布"
        severe = "严重（5分）"
        high = "较高（4分）"
        medium = "中等（3分）"
        low = "一般（2分）"
        no_contr = "未检测到矛盾 ✅"
        ewma_summary = "EWMA 基线状态摘要"
        metric_label = "指标"
        within_label = "基线内"
        out_of_label = "超出基线"
        contr_details = "矛盾详情"
        metric_col = "指标"
        season_col = "季度"
        type_col = "类型"
        severity_col = "严重程度"
        evidence_col = "证据"

    lines = [
        f"## {title}",
        "",
        f"### {summary}",
        f"- **{total}**: {total_contr}",
    ]

    if total_contr == 0:
        lines.append(f"- {no_contr}")
    else:
        # 按严重程度统计
        by_severity = {5: 0, 4: 0, 3: 0, 2: 0}
        for contr in contradictions.get("contradictions", []):
            sev = contr.get("severity_score", 2)
            by_severity[sev] = by_severity.get(sev, 0) + 1

        lines.append(f"- **{severity_dist}:**")
        lines.append(f"  - {severe}: {by_severity.get(5, 0)}")
        lines.append(f"  - {high}: {by_severity.get(4, 0)}")
        lines.append(f"  - {medium}: {by_severity.get(3, 0)}")
        lines.append(f"  - {low}: {by_severity.get(2, 0)}")

    # EWMA 基线摘要
    lines.append("")
    lines.append(f"### {ewma_summary}")
    for mr in ewma_results.get("metric_results", []):
        metric_name = mr["metric_name"]
        within_count = sum(
            1 for cv in mr["current_values"]
            if cv.get("is_within_bounds", True)
        )
        total_count = len(mr["current_values"])
        status = f"{within_label}" if within_count == total_count else f"{out_of_label}"
        lines.append(f"- {metric_name}: {status} ({within_count}/{total_count})")

    # 矛盾详情（前10条）
    if contradictions.get("contradictions"):
        lines.append("")
        lines.append(f"### {contr_details}")
        lines.append("")
        lines.append(f"| {metric_col} | {season_col} | {type_col} | {severity_col} |")
        lines.append(f"| --- | --- | --- | --- |")

        for contr in contradictions.get("contradictions", [])[:10]:
            metric_name = contr.get("metric_name", "未知")
            season = contr.get("season", "未知")
            rule = contr.get("rule", 5)
            rule_desc = CONTRADICTION_DESCRIPTIONS.get(rule, "未知")
            severity = contr.get("severity_score", 2)

            # 严重程度 emoji
            if severity >= 4:
                sev_emoji = "🔴"
            elif severity >= 3:
                sev_emoji = "🟡"
            else:
                sev_emoji = "🟢"

            lines.append(
                f"| {metric_name} | {season} | {rule_desc} | {sev_emoji} {severity}/5 |"
            )

        if len(contradictions.get("contradictions", [])) > 10:
            remaining = len(contradictions["contradictions"]) - 10
            lines.append("")
            lines.append(f"> ... {remaining} more contradictions (use HTML report for full list)")

    return "\n".join(lines)


def push_webhook(
    url: str,
    ewma_results: dict[str, Any],
    contradictions: dict[str, Any],
    retry: int = 3,
    timeout: int = 10,
    lang: str = "zh",
) -> tuple[bool, str]:
    """
    推送告警到 Webhook URL

    Args:
        url: Webhook URL
        ewma_results: EWMA 分析结果
        contradictions: 矛盾检测结果
        retry: 重试次数
        timeout: 请求超时（秒）
        lang: 语言

    Returns:
        (成功标志, 消息)
    """
    if not HAS_REQUESTS:
        return False, "requests library not installed"

    message = format_markdown_message(ewma_results, contradictions, lang=lang)

    # 企业微信/钉钉 Markdown 格式
    payload = {
        "msgtype": "markdown",
        "markdown": {
            "content": message,
        },
    }

    last_error = ""
    for attempt in range(retry):
        try:
            response = requests.post(
                url,
                json=payload,
                headers={"Content-Type": "application/json"},
                timeout=timeout,
            )

            if response.status_code == 200:
                result = response.json()
                if result.get("errcode", 0) == 0:
                    return True, f"Webhook pushed successfully (attempt {attempt + 1})"
                else:
                    last_error = f"Webhook API error: {result.get('errmsg', 'unknown')}"
            else:
                last_error = f"HTTP {response.status_code}: {response.text[:100]}"

        except requests.exceptions.Timeout:
            last_error = f"Request timeout (attempt {attempt + 1}/{retry})"
        except requests.exceptions.RequestException as e:
            last_error = f"Request error: {str(e)} (attempt {attempt + 1}/{retry})"

        if attempt < retry - 1:
            time.sleep(1)  # 重试前等待1秒

    return False, f"Failed after {retry} attempts: {last_error}"


def push_webhook_if_enabled(
    url: Optional[str],
    ewma_results: dict[str, Any],
    contradictions: dict[str, Any],
    retry: int = 3,
    lang: str = "zh",
    logger: Optional[logging.Logger] = None,
) -> None:
    """
    如果提供了 URL，则推送 Webhook

    Args:
        url: Webhook URL (如果为 None 则不推送)
        ewma_results: EWMA 分析结果
        contradictions: 矛盾检测结果
        retry: 重试次数
        lang: 语言
        logger: 日志记录器
    """
    if not url:
        return

    if logger:
        logger.info(f"Pushing webhook to {url}", extra={"retry": retry})

    success, message = push_webhook(url, ewma_results, contradictions, retry=retry, lang=lang)

    if logger:
        if success:
            logger.info(f"Webhook push success: {message}")
        else:
            logger.error(f"Webhook push failed: {message}")

    return
