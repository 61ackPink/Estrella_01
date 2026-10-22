"""
-*- coding: utf-8 -*-
@File  : filters.py
@Author: 61ackPink
@Time  : 2026/10/22
@Desc  : 日志敏感信息过滤器
"""

import logging
import re


class SensitiveDataFilter(logging.Filter):
    """隐藏日志消息中的密码、Token和认证信息。"""

    SENSITIVE_PATTERN = re.compile(
        r"(?i)"
        r"(password|password_confirm|token|access_token|"
        r"refresh_token|authorization)"
        r"([\"']?\s*[:=]\s*[\"']?)"
        r"([^\s,\"'}]+)"
    )

    BEARER_PATTERN = re.compile(
        r"(?i)(Bearer\s+)[A-Za-z0-9\-._~+/]+=*"
    )

    def filter(self, record):
        """在日志输出前替换敏感信息。"""
        message = record.getMessage()

        message = self.SENSITIVE_PATTERN.sub(
            r"\1\2***",
            message,
        )
        message = self.BEARER_PATTERN.sub(
            r"\1***",
            message,
        )

        record.msg = message
        record.args = ()

        return True