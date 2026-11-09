"""
-*- coding: utf-8 -*-
@File  : custom_json_renderer.py
@Author: 61ackPink
@Time  : 2026/10/22
@Desc  : 自定义JSON响应渲染器
"""

from rest_framework.renderers import JSONRenderer


class CustomJSONRenderer(JSONRenderer):
    """Estrella自定义JSON响应渲染器。"""

    def render(
        self,
        data,
        accepted_media_type=None,
        renderer_context=None,
    ):
        """统一包装响应结构并支持自定义业务消息。"""
        if not renderer_context:
            return super().render(
                data,
                accepted_media_type,
                renderer_context,
            )

        response = renderer_context.get("response")

        if response is None:
            return super().render(
                data,
                accepted_media_type,
                renderer_context,
            )

        status_code = response.status_code
        is_success = status_code < 400
        custom_message = getattr(response, "message", None)

        if is_success:
            result = {
                "code": status_code,
                "message": custom_message or "success",
                "data": data,
            }
        else:
            result = {
                "code": status_code,
                "message": custom_message or "error",
                "data": None,
            }

            if data is not None:
                result["errors"] = data

        return super().render(
            result,
            accepted_media_type,
            renderer_context,
        )
