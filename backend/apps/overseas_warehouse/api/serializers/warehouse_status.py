"""
-*- coding: utf-8 -*-
@File  : warehouse_status.py
@Author: 61ackPink
@Time  : 2026/12/01
@Desc  : 校验仓库开关的输入
"""

from collections.abc import Mapping

from rest_framework import serializers


class WarehouseStatusSerializer(serializers.Serializer):
    """接收原始文本仓库编码和明确的启用状态。"""

    warehouse_code = serializers.CharField(max_length=100)
    is_active = serializers.BooleanField()

    def to_internal_value(self, data):
        """检查输入类型，避免把数字当仓库编码或把字符串当开关。"""
        if isinstance(data, Mapping):
            if data.keys() - self.fields.keys():
                raise serializers.ValidationError({"non_field_errors": ["请求包含不支持的字段。"]})
            if "warehouse_code" in data and not isinstance(data["warehouse_code"], str):
                raise serializers.ValidationError({"warehouse_code": ["仓库编码必须是文本。"]})
            if "is_active" in data and not isinstance(data["is_active"], bool):
                raise serializers.ValidationError({"is_active": ["启用状态必须是布尔值。"]})
        return super().to_internal_value(data)
