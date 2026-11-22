"""
-*- coding: utf-8 -*-
@File  : writers.py
@Author: 61ackPink
@Time  : 2026/11/22
@Desc  : Excel 工作簿二进制写出工具
"""

from io import BytesIO


def serialize_workbook(workbook):
    """保存工作簿并关闭资源，返回可用于下载的 xlsx 二进制。"""
    output = BytesIO()
    try:
        workbook.save(output)
        return output.getvalue()
    finally:
        workbook.close()
