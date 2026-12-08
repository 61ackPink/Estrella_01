"""
-*- coding: utf-8 -*-
@File  : defaults.py
@Author: 61ackPink
@Time : 2026/12/8
@Desc : 默认仓库设置的请求和返回格式
"""

from collections.abc import Mapping

from rest_framework import serializers

from apps.warehouse.api.serializers.warehouse import WarehouseInfoSerializer


class WarehouseDefaultInfoSerializer(serializers.Serializer):
    """返回当前选中的仓库，未设置时返回空值。"""

    default_warehouse = WarehouseInfoSerializer(read_only=True, allow_null=True)


class WarehouseDefaultSerializer(serializers.Serializer):
    """传入仓库 ID 设置默认仓库，传 null 清除默认仓库。"""

    default_warehouse_id = serializers.IntegerField(min_value=1, allow_null=True)

    def to_internal_value(self, data):
        if isinstance(data, Mapping):
            if data.keys() - self.fields.keys():
                raise serializers.ValidationError({
                    "non_field_errors": ["请求包含不支持修改的字段。"],
                })
            warehouse_id = data.get("default_warehouse_id")
            if warehouse_id is not None and type(warehouse_id) is not int:
                raise serializers.ValidationError({
                    "default_warehouse_id": "请传入整数仓库 ID 或 null。",
                })

        return super().to_internal_value(data)
