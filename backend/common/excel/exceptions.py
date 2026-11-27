"""
-*- coding: utf-8 -*-
@File  : exceptions.py
@Author: 61ackPink
@Time  : 2026/11/22
@Desc  : Excel 公共文件与契约校验异常
"""


class ExcelFileError(Exception):
    """携带稳定公共编码的 Excel 文件错误。"""

    def __init__(self, code, message):
        self.code = code
        self.message = message
        super().__init__(message)
