"""
-*- coding: utf-8 -*-
@File  : warehouse.py
@Author: 61ackPink
@Time  : 2026/12/8
@Desc  : 仓库公开信息和启停请求序列化
"""

from collections.abc import Mapping

from rest_framework import serializers


class WarehouseInfoSerializer(serializers.Serializer):
    """返回本地仓库的公开信息和启停状态。"""

    id = serializers.IntegerField(read_only=True)
    warehouse_code = serializers.CharField(read_only=True)
    name = serializers.CharField(read_only=True, allow_null=True)
    site_code = serializers.CharField(read_only=True, allow_null=True)
    is_enabled = serializers.BooleanField(read_only=True)


class WarehouseStatusSerializer(serializers.Serializer):
    """校验修改仓库启停状态的请求。"""

    is_enabled = serializers.BooleanField()

    def to_internal_value(self, data):
        """只接收必填的布尔字段 is_enabled。"""
        if isinstance(data, Mapping):
            if data.keys() - self.fields.keys():
                raise serializers.ValidationError({
                    "non_field_errors": ["请求包含不支持修改的字段。"],
                })

            if "is_enabled" not in data:
                raise serializers.ValidationError({
                    "is_enabled": "请填写仓库启停状态。",
                })

            if not isinstance(data["is_enabled"], bool):
                raise serializers.ValidationError({
                    "is_enabled": "请传入布尔值 true 或 false。",
                })

        return super().to_internal_value(data)
