"""
-*- coding: utf-8 -*-
@File  : exceptions.py
@Author: 61ackPink
@Time  : 2026/11/17
@Desc  : 图片资源业务异常
"""


class ImageAssetManageError(Exception):
    """图片资源管理错误。"""

    def __init__(
        self,
        message,
        code="image_asset_manage_error",
    ):
        self.message = message
        self.code = code
        super().__init__(message)
