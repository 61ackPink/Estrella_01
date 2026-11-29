"""
-*- coding: utf-8 -*-
@File  : errors.py
@Author: 61ackPink
@Time  : 2026/11/27
@Desc  : 保留可以安全返回给页面的 ERP 错误
"""

class ERPConnectionError(Exception):
    """这里的文字可以给用户看，不能放供应商原文或账号资料。"""

    def __init__(self, code, message, *, status_code=502):
        super().__init__(message)
        self.code = code
        self.status_code = status_code
