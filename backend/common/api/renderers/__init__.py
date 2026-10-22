"""
-*- coding: utf-8 -*-
@File  : __init__.py
@Author: 61ackPink
@Time  : 2026/10/22
@Desc  : 公共API渲染器统一导出
"""

from common.api.renderers.custom_json_renderer import CustomJSONRenderer

__all__ = [
    "CustomJSONRenderer",
]