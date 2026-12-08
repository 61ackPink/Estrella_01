"""
-*- coding: utf-8 -*-
@File  : connection.py
@Author: 61ackPink
@Time : 2026/12/8 10:42
@Desc : 第三方连接序列化
"""

from collections.abc import Mapping
from rest_framework import serializers

from apps.integrations.models import IntegrationConnection


class ConnectionCreateSerializer(serializers.Serializer):
    """
    连接-校验创建
    """
    name = serializers.CharField(max_length=100)
    provider_code = serializers.ChoiceField(
        choices=IntegrationConnection.Provider.choices,
        error_messages={"invalid_choice": "请选择支持的服务商。"},
    )
    credentials = serializers.DictField(write_only=True)

    # 新增服务商时，在这里登记它需要的凭据字段
    credential_fields = {
        IntegrationConnection.Provider.YC: ("app_key", "app_secret"),
    }

    def to_internal_value(self, data):
        """拒绝请求体里的未知字段。"""
        if isinstance(data, Mapping) and data.keys() - self.fields.keys():
            raise serializers.ValidationError({
                "non_field_errors": ["请求包含不支持的字段。"],
            })
        return super().to_internal_value(data)

    def validate(self, attrs):
        """按服务商检查凭据字段，保留凭据原值。"""
        fields = self.credential_fields.get(attrs["provider_code"])
        if fields is None:
            raise serializers.ValidationError({
                "provider_code": "该服务商暂不支持创建连接。",
            })

        credentials = attrs["credentials"]
        if credentials.keys() - set(fields):
            raise serializers.ValidationError({
                "credentials": {"non_field_errors": ["凭据包含不支持的字段。"]},
            })

        errors = {}
        for field in fields:
            value = credentials.get(field)
            if not isinstance(value, str) or not value.strip():
                errors[field] = "请填写非空字符串。"
            elif len(value) > 1024:
                errors[field] = "长度不能超过 1024 个字符。"

        if errors:
            raise serializers.ValidationError({"credentials": errors})

        return attrs
    

class ConnectionUpdateSerializer(serializers.Serializer):
    """
    连接-校验更新
    """
    name = serializers.CharField(max_length=100, required=False)
    is_active = serializers.BooleanField(required=False)

    def to_internal_value(self, data):
        """拒绝未声明的字段，并检查原始 JSON 值的类型。"""
        if isinstance(data, Mapping):
            if data.keys() - self.fields.keys():
                raise serializers.ValidationError({
                    "non_field_errors": ["请求包含不支持修改的字段。"],
                })

            if "name" in data and not isinstance(data["name"], str):
                raise serializers.ValidationError({
                    "name": "连接名称必须是字符串。",
                })

            if "is_active" in data and not isinstance(data["is_active"], bool):
                raise serializers.ValidationError({
                    "is_active": "请传入布尔值 true 或 false。",
                })

        return super().to_internal_value(data)

    def validate(self, attrs):
        """至少提交一个可修改的字段。"""
        if not attrs:
            raise serializers.ValidationError("请至少提交一个修改字段。")
        return attrs


class ConnectionInfoSerializer(serializers.Serializer):
    """
    返回连接的公开信息
    """

    id = serializers.IntegerField(read_only=True)
    name = serializers.CharField(read_only=True)
    provider_code = serializers.CharField(read_only=True)
    is_active = serializers.BooleanField(read_only=True)


