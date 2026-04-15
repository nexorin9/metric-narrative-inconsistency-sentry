"""
日志记录模块

提供结构化日志记录功能：
- JSON 格式日志
- 日志轮转（maxBytes=10MB，backupCount=5）
- 日志文件输出到 logs/metric-sentry.log
- 支持 --verbose 参数控制日志级别
"""

import json
import logging
import sys
from datetime import datetime
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Optional


class JSONFormatter(logging.Formatter):
    """JSON 格式化器"""

    def format(self, record: logging.LogRecord) -> str:
        log_data = {
            "timestamp": datetime.fromtimestamp(record.created).isoformat(),
            "level": record.levelname,
            "module": record.module,
            "function": record.funcName,
            "line": record.lineno,
            "message": record.getMessage(),
        }
        # 添加额外字段
        if hasattr(record, "extra"):
            log_data.update(record.extra)

        # 添加异常信息
        if record.exc_info:
            log_data["exception"] = self.formatException(record.exc_info)

        return json.dumps(log_data, ensure_ascii=False)


def setup_logger(
    verbose: bool = False,
    log_file: str = "logs/metric-sentry.log",
    max_bytes: int = 10 * 1024 * 1024,  # 10MB
    backup_count: int = 5,
) -> logging.Logger:
    """
    配置日志记录器

    Args:
        verbose: 是否输出详细日志（DEBUG 级别）
        log_file: 日志文件路径
        max_bytes: 单个日志文件最大字节数
        backup_count: 保留的备份文件数量

    Returns:
        配置好的 Logger 实例
    """
    # 创建 logs 目录
    log_path = Path(log_file)
    log_path.parent.mkdir(parents=True, exist_ok=True)

    # 创建 logger
    logger = logging.getLogger("metric_sentry")

    # 设置日志级别
    level = logging.DEBUG if verbose else logging.INFO
    logger.setLevel(level)

    # 清除已有的 handlers
    logger.handlers.clear()

    # JSON 文件 handler（带轮转）
    file_handler = RotatingFileHandler(
        log_file,
        maxBytes=max_bytes,
        backupCount=backup_count,
        encoding="utf-8",
    )
    file_handler.setLevel(logging.DEBUG)  # 文件记录所有级别的日志
    file_handler.setFormatter(JSONFormatter())

    # 控制台 handler
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(level)
    # 控制台使用简单的文本格式
    console_formatter = logging.Formatter(
        "%(asctime)s - %(levelname)s - %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    console_handler.setFormatter(console_formatter)

    # 添加 handlers
    logger.addHandler(file_handler)
    logger.addHandler(console_handler)

    return logger


def get_logger(name: Optional[str] = None) -> logging.Logger:
    """
    获取 Logger 实例

    如果尚未配置，返回一个临时 logger（会在 setup_logger 时替换）

    Args:
        name: Logger 名称（默认为 "metric_sentry"）

    Returns:
        Logger 实例
    """
    if name:
        return logging.getLogger(f"metric_sentry.{name}")
    return logging.getLogger("metric_sentry")


# 全局 logger 实例（延迟初始化）
_logger: Optional[logging.Logger] = None


def init_logger(verbose: bool = False) -> logging.Logger:
    """初始化全局 logger"""
    global _logger
    if _logger is None:
        _logger = setup_logger(verbose=verbose)
    return _logger


def get_logger() -> logging.Logger:
    """获取全局 logger（如果未初始化则创建一个临时 logger）"""
    global _logger
    if _logger is None:
        _logger = setup_logger(verbose=False)
    return _logger