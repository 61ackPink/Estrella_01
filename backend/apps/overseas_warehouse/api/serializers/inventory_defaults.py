"""
-*- coding: utf-8 -*-
@File  : inventory_defaults.py
@Author: 61ackPink
@Time  : 2026/12/01
@Desc  : 校验库存页默认账号、地区和仓库的输入
"""

from collections.abc import Mapping

from rest_framework import serializers


class DefaultsSerializer(serializers.Serializer):
    """校验默认设置，避免客户端提交接口未声明的字段。"""

    def to_internal_value(self, data):
        """有多余字段时统一报错，不复述用户传入的字段名。"""
        if isinstance(data, Mapping) and data.keys() - self.fields.keys():
            raise serializers.ValidationError({"non_field_errors": ["请求包含不支持的字段。"]})
        return super().to_internal_value(data)


class InventoryDefaultsSerializer(DefaultsSerializer):
    """接收默认连接编号，传 null 表示清除默认账号。"""

    default_connection_id = serializers.IntegerField(allow_null=True, min_value=1, max_value=2**63 - 1)


class ERPCodeField(serializers.CharField):
    """ERP 编码按文本处理，保留仓库编号的前导零。"""

    def to_internal_value(self, data):
        """拒绝数字等非字符串值，不替调用方猜测编码。"""
        if not isinstance(data, str):
            self.fail("invalid")
        return super().to_internal_value(data)


class ConnectionDefaultsSerializer(DefaultsSerializer):
    """把地区和仓库作为一组保存，调用方用 null 明确清除其中一项。"""

    default_site_code = ERPCodeField(allow_null=True, max_length=100)
    default_warehouse_code = ERPCodeField(allow_null=True, max_length=100)
