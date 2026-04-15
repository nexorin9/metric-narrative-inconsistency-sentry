"""
告警订阅模块

用户配置关注的指标和严重程度阈值，当检测到矛盾时根据订阅规则过滤并发送邮件/短信告警。
"""

import smtplib
import logging
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from typing import Any, Optional
from pathlib import Path

try:
    import yaml
    HAS_PYYAML = True
except ImportError:
    HAS_PYYAML = False


class SubscriptionRule:
    """订阅规则"""

    def __init__(
        self,
        name: str,
        metric_ids: list[str],
        rule_types: list[int],
        min_severity: int,
        enabled: bool = True,
    ):
        self.name = name
        self.metric_ids = metric_ids  # 空列表表示所有指标
        self.rule_types = rule_types  # 空列表表示所有规则类型
        self.min_severity = min_severity  # 最低严重程度（1-5）
        self.enabled = enabled

    def matches(self, contradiction: dict[str, Any]) -> bool:
        """
        检查矛盾是否匹配此订阅规则

        Args:
            contradiction: 矛盾记录

        Returns:
            是否匹配
        """
        if not self.enabled:
            return False

        # 检查严重程度
        severity = contradiction.get("severity_score", 0)
        if severity < self.min_severity:
            return False

        # 检查指标ID
        if self.metric_ids:
            metric_id = contradiction.get("metric_id", "")
            if metric_id not in self.metric_ids:
                return False

        # 检查规则类型
        if self.rule_types:
            rule_type = contradiction.get("rule", 0)
            if rule_type not in self.rule_types:
                return False

        return True


class SubscriptionRuleParser:
    """订阅规则解析器"""

    @staticmethod
    def parse_file(config_path: str) -> list[SubscriptionRule]:
        """
        从 YAML 文件解析订阅规则

        Args:
            config_path: 配置文件路径

        Returns:
            订阅规则列表
        """
        if not HAS_PYYAML:
            raise ImportError("pyyaml is required for parsing subscription config")

        with open(config_path, "r", encoding="utf-8") as f:
            config = yaml.safe_load(f)

        return SubscriptionRuleParser.parse_config(config)

    @staticmethod
    def parse_config(config: dict[str, Any]) -> list[SubscriptionRule]:
        """
        从配置字典解析订阅规则

        Args:
            config: 配置字典

        Returns:
            订阅规则列表
        """
        rules = []
        subscriptions = config.get("subscriptions", [])

        for sub in subscriptions:
            name = sub.get("name", "未命名")
            metric_ids = sub.get("metric_ids", [])
            rule_types = sub.get("rule_types", [])
            min_severity = sub.get("min_severity", 2)
            enabled = sub.get("enabled", True)

            rules.append(
                SubscriptionRule(
                    name=name,
                    metric_ids=metric_ids,
                    rule_types=rule_types,
                    min_severity=min_severity,
                    enabled=enabled,
                )
            )

        return rules


def filter_contradictions_by_subscription(
    contradictions: dict[str, Any],
    rules: list[SubscriptionRule],
) -> dict[str, Any]:
    """
    根据订阅规则过滤矛盾

    Args:
        contradictions: 矛盾检测结果
        rules: 订阅规则列表

    Returns:
        过滤后的矛盾结果
    """
    filtered_list = []

    for contr in contradictions.get("contradictions", []):
        for rule in rules:
            if rule.matches(contr):
                filtered_list.append(contr)
                break  # 只添加一次

    # 重新计算总数
    filtered_contradictions = {
        "contradictions": filtered_list,
        "total_contradictions": len(filtered_list),
    }

    return filtered_contradictions


def send_email_alert(
    smtp_host: str,
    smtp_port: int,
    smtp_user: str,
    smtp_password: str,
    from_email: str,
    to_emails: list[str],
    subject: str,
    body: str,
    retry: int = 3,
    logger: Optional[logging.Logger] = None,
) -> tuple[bool, str]:
    """
    发送邮件告警

    Args:
        smtp_host: SMTP 服务器地址
        smtp_port: SMTP 端口
        smtp_user: SMTP 用户名
        smtp_password: SMTP 密码
        from_email: 发件人邮箱
        to_emails: 收件人邮箱列表
        subject: 邮件主题
        body: 邮件正文（HTML）
        retry: 重试次数
        logger: 日志记录器

    Returns:
        (成功标志, 消息)
    """
    last_error = ""

    for attempt in range(retry):
        try:
            # 创建邮件
            msg = MIMEMultipart("alternative")
            msg["Subject"] = subject
            msg["From"] = from_email
            msg["To"] = ", ".join(to_emails)

            # 添加 HTML 正文
            html_part = MIMEText(body, "html", "utf-8")
            msg.attach(html_part)

            # 发送邮件
            if smtp_port == 465:
                # SSL
                with smtplib.SMTP_SSL(smtp_host, smtp_port) as server:
                    server.login(smtp_user, smtp_password)
                    server.sendmail(from_email, to_emails, msg.as_string())
            else:
                # TLS
                with smtplib.SMTP(smtp_host, smtp_port) as server:
                    server.starttls()
                    server.login(smtp_user, smtp_password)
                    server.sendmail(from_email, to_emails, msg.as_string())

            success_msg = f"Email sent successfully to {to_emails} (attempt {attempt + 1})"
            if logger:
                logger.info(success_msg)
            return True, success_msg

        except smtplib.SMTPAuthenticationError as e:
            last_error = f"SMTP authentication failed: {str(e)}"
        except smtplib.SMTPException as e:
            last_error = f"SMTP error: {str(e)}"
        except Exception as e:
            last_error = f"Email send failed: {str(e)}"

        if attempt < retry - 1:
            import time
            time.sleep(1)  # 重试前等待

    error_msg = f"Failed after {retry} attempts: {last_error}"
    if logger:
        logger.error(error_msg)
    return False, error_msg


def format_email_body(
    ewma_results: dict[str, Any],
    contradictions: dict[str, Any],
    subscription_name: str,
    lang: str = "zh",
) -> str:
    """
    格式化邮件正文（HTML）

    Args:
        ewma_results: EWMA 分析结果
        contradictions: 矛盾检测结果
        subscription_name: 订阅规则名称
        lang: 语言

    Returns:
        HTML 格式的邮件正文
    """
    total_contr = contradictions.get("total_contradictions", 0)

    if lang == "en":
        title = "Metric-Narrative Consistency Alert"
        summary_title = "Alert Summary"
        subscription_label = "Subscription"
        total_label = "Total Alerts"
        severity_label = "Severity Distribution"
        no_alerts = "No alerts matching your subscription criteria"
    else:
        title = "上报指标「数字正常叙述异常」告警"
        summary_title = "告警摘要"
        subscription_label = "订阅规则"
        total_label = "告警总数"
        severity_label = "严重程度分布"
        no_alerts = "没有符合订阅条件的告警"

    # 构建 HTML
    html = f"""
    <!DOCTYPE html>
    <html>
    <head>
        <meta charset="utf-8">
        <title>{title}</title>
        <style>
            body {{ font-family: Arial, sans-serif; line-height: 1.6; color: #333; }}
            .container {{ max-width: 800px; margin: 0 auto; padding: 20px; }}
            .header {{ background: #dc3545; color: white; padding: 20px; border-radius: 5px 5px 0 0; }}
            .content {{ background: #f8f9fa; padding: 20px; border: 1px solid #dee2e6; }}
            .summary {{ background: white; padding: 15px; margin: 10px 0; border-radius: 5px; }}
            .alert-item {{ background: white; padding: 10px; margin: 5px 0; border-left: 4px solid #dc3545; }}
            .severity-high {{ border-left-color: #dc3545; }}
            .severity-medium {{ border-left-color: #ffc107; }}
            .severity-low {{ border-left-color: #28a745; }}
            .footer {{ background: #e9ecef; padding: 10px; text-align: center; font-size: 12px; color: #6c757d; }}
        </style>
    </head>
    <body>
        <div class="container">
            <div class="header">
                <h2>{title}</h2>
            </div>
            <div class="content">
                <div class="summary">
                    <h3>{summary_title}</h3>
                    <p><strong>{subscription_label}:</strong> {subscription_name}</p>
                    <p><strong>{total_label}:</strong> {total_contr}</p>
                </div>
    """

    if total_contr == 0:
        html += f"<p>{no_alerts}</p>"
    else:
        # 按严重程度统计
        by_severity = {5: 0, 4: 0, 3: 0, 2: 0}
        for contr in contradictions.get("contradictions", []):
            sev = contr.get("severity_score", 2)
            by_severity[sev] = by_severity.get(sev, 0) + 1

        html += f"""
                <div class="summary">
                    <h4>{severity_label}</h4>
                    <ul>
                        <li>🔴 严重（5分）: {by_severity.get(5, 0)}</li>
                        <li>🟡 较高（4分）: {by_severity.get(4, 0)}</li>
                        <li>🟠 中等（3分）: {by_severity.get(3, 0)}</li>
                        <li>🟢 一般（2分）: {by_severity.get(2, 0)}</li>
                    </ul>
                </div>
                <h3>告警详情</h3>
        """

        for contr in contradictions.get("contradictions", [])[:20]:
            metric_name = contr.get("metric_name", "未知")
            season = contr.get("season", "未知")
            rule = contr.get("rule", 5)
            severity = contr.get("severity_score", 2)

            severity_class = "high" if severity >= 4 else "medium" if severity >= 3 else "low"
            severity_icon = "🔴" if severity >= 4 else "🟡" if severity >= 3 else "🟢"

            html += f"""
                <div class="alert-item severity-{severity_class}">
                    <strong>{metric_name}</strong> ({season}) {severity_icon} {severity}/5
                    <br>
                    <small>{contr.get('description', '')}</small>
                </div>
            """

        if len(contradictions.get("contradictions", [])) > 20:
            remaining = len(contradictions["contradictions"]) - 20
            html += f"<p><em>... 还有 {remaining} 条告警，请查看完整报告</em></p>"

    html += """
            </div>
            <div class="footer">
                <p>本邮件由 Metric-Narrative Inconsistency Sentry 自动发送</p>
            </div>
        </div>
    </body>
    </html>
    """

    return html


def send_subscription_alerts(
    smtp_host: str,
    smtp_port: int,
    smtp_user: str,
    smtp_password: str,
    from_email: str,
    to_emails: list[str],
    ewma_results: dict[str, Any],
    contradictions: dict[str, Any],
    subscription_rules: list[SubscriptionRule],
    retry: int = 3,
    lang: str = "zh",
    logger: Optional[logging.Logger] = None,
) -> tuple[bool, str]:
    """
    根据订阅规则发送邮件告警

    Args:
        smtp_host: SMTP 服务器地址
        smtp_port: SMTP 端口
        smtp_user: SMTP 用户名
        smtp_password: SMTP 密码
        from_email: 发件人邮箱
        to_emails: 收件人邮箱列表
        ewma_results: EWMA 分析结果
        contradictions: 矛盾检测结果
        subscription_rules: 订阅规则列表
        retry: 重试次数
        lang: 语言
        logger: 日志记录器

    Returns:
        (成功标志, 消息)
    """
    if not subscription_rules:
        return False, "No subscription rules configured"

    # 按订阅规则分组发送
    all_success = True
    messages = []

    for rule in subscription_rules:
        if not rule.enabled:
            continue

        # 过滤矛盾
        filtered = filter_contradictions_by_subscription(
            {"contradictions": [c for c in contradictions.get("contradictions", []) if rule.matches(c)], "total_contradictions": 0},
            [rule]
        )

        if filtered["total_contradictions"] == 0:
            if logger:
                logger.info(f"Subscription rule '{rule.name}' has no matching contradictions, skipping email")
            continue

        # 格式化邮件正文
        subject = f"[Metric Sentry] {rule.name} - {filtered['total_contradictions']} alerts"
        body = format_email_body(ewma_results, filtered, rule.name, lang=lang)

        # 发送邮件
        success, msg = send_email_alert(
            smtp_host=smtp_host,
            smtp_port=smtp_port,
            smtp_user=smtp_user,
            smtp_password=smtp_password,
            from_email=from_email,
            to_emails=to_emails,
            subject=subject,
            body=body,
            retry=retry,
            logger=logger,
        )

        messages.append(msg)
        if not success:
            all_success = False

    if all_success and messages:
        return True, f"All subscription alerts sent successfully ({len(messages)} emails)"
    elif not messages:
        return True, "No emails to send (no matching contradictions)"
    else:
        return False, "; ".join(messages)


def load_subscription_rules(config_path: Optional[str] = None) -> list[SubscriptionRule]:
    """
    加载订阅规则

    Args:
        config_path: 配置文件路径（如果为 None，使用默认配置）

    Returns:
        订阅规则列表
    """
    if config_path is None:
        # 使用默认配置（空规则）
        return []

    path = Path(config_path)
    if not path.exists():
        return []

    return SubscriptionRuleParser.parse_file(str(path))
