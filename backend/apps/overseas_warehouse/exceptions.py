"""
-*- coding: utf-8 -*-
@File  : exceptions.py
@Author: 61ackPink
@Time  : 2026/11/30
@Desc  : 海外仓连接服务的安全错误
"""


class ConnectionServiceError(Exception):
    """错误只携带固定文案，后续接口可以直接使用。"""

    def __init__(self, code, message):
        """保存供接口判断的错误编码，以及能安全展示给用户的提示。"""
        self.code = code
        super().__init__(message)
