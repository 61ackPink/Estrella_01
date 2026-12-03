"""
-*- coding: utf-8 -*-
@File  : web_account.py
@Author: 61ackPink
@Time  : 2026/12/02
@Desc  : 校验网页采集账号的保存参数
"""

from collections.abc import Mapping

from rest_framework import serializers

from apps.overseas_warehouse.api.serializers.connection import CredentialField


class WebAccountSerializer(serializers.Serializer):
    """首次配置和替换都需要完整的一套网页账号。"""

    username = CredentialField(write_only=True, max_length=255)
    password = CredentialField(write_only=True, max_length=1024, trim_whitespace=False)

    def to_internal_value(self, data):
        """
        检查请求只包含网页账号和密码，再校验字段。

        Args:
            data: 前端提交的 JSON 请求体。

        Returns:
            校验通过的用户名和密码，仅交给保存服务。
        """
        # 误填的字段名里也可能有凭据，错误只返回固定提示。
        if isinstance(data, Mapping) and data.keys() - self.fields.keys():
            raise serializers.ValidationError({"non_field_errors": ["请求包含不支持的字段。"]})
        return super().to_internal_value(data)
