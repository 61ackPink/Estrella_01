"""
-*- coding: utf-8 -*-
@File  : warehouse_binding.py
@Author: 61ackPink
@Time  : 2026/11/30
@Desc  : 校验仓库绑定输入并返回本地保存的资料
"""

from collections.abc import Mapping

from rest_framework import serializers

from apps.overseas_warehouse.models import OverseasWarehouseBinding


class WarehouseBindingCreateSerializer(serializers.Serializer):
    """前端只提交仓库编码，名称和站点由后端向 ERP 核对。"""

    warehouse_code = serializers.CharField(max_length=100)

    def to_internal_value(self, data):
        """拒绝数字编码和额外字段，保留 055 这样的原始文本编号。"""
        if isinstance(data, Mapping):
            if data.keys() - self.fields.keys():
                raise serializers.ValidationError({"non_field_errors": ["请求包含不支持的字段。"]})
            if "warehouse_code" in data and not isinstance(data["warehouse_code"], str):
                raise serializers.ValidationError({"warehouse_code": ["仓库编码必须是文本。"]})
        return super().to_internal_value(data)


class WarehouseBindingInfoSerializer(serializers.ModelSerializer):
    """给配置页返回绑定编号、连接编号以及已核实的仓库资料。"""

    connection_id = serializers.IntegerField(read_only=True)

    class Meta:
        model = OverseasWarehouseBinding
        fields = ("id", "connection_id", "warehouse_code", "warehouse_name", "site_code", "created_at")
