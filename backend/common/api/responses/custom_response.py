"""
-*- coding: utf-8 -*-
@File  : custom_response.py
@Author: 61ackPink
@Time  : 2026/10/22
@Desc  : 自定义API响应对象
"""

from rest_framework.response import Response


class CustomResponse(Response):
    """支持自定义业务消息的DRF响应对象。"""

    def __init__(
        self,
        data=None,
        message=None,
        status=None,
        template_name=None,
        headers=None,
        exception=False,
        content_type=None,
    ):
        super().__init__(
            data=data,
            status=status,
            template_name=template_name,
            headers=headers,
            exception=exception,
            content_type=content_type,
        )

        self.message = message