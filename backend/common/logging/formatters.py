"""
-*- coding: utf-8 -*-
@File  : formatters.py
@Author: 61ackPink
@Time  : 2026/10/22
@Desc  : 控制台日志格式器
"""

import copy
import logging


class ColorConsoleFormatter(logging.Formatter):
    """为不同日志级别添加图标和控制台颜色。"""

    RESET = "\033[0m"

    LEVEL_COLORS = {
        logging.DEBUG: "\033[36m",
        logging.INFO: "\033[32m",
        logging.WARNING: "\033[33m",
        logging.ERROR: "\033[31m",
        logging.CRITICAL: "\033[35m",
    }

    LEVEL_ICONS = {
        logging.DEBUG: "🐛",
        logging.INFO: "ℹ️",
        logging.WARNING: "⚠️",
        logging.ERROR: "❌",
        logging.CRITICAL: "💀",
    }

    def format(self, record):
        """复制日志记录后添加颜色，避免影响其他处理器。"""
        copied_record = copy.copy(record)

        color = self.LEVEL_COLORS.get(
            copied_record.levelno,
            "",
        )
        icon = self.LEVEL_ICONS.get(
            copied_record.levelno,
            "",
        )

        copied_record.icon = icon
        copied_record.levelname = (
            f"{color}{copied_record.levelname}{self.RESET}"
        )

        return super().format(copied_record)