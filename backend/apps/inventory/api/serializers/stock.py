"""
-*- coding: utf-8 -*-
@File  : stock.py
@Author: 61ackPink
@Time  : 2026/12/01
@Desc  : 校验单仓库存查询参数
"""

from django.http import QueryDict
from rest_framework import serializers


class StockQuerySerializer(serializers.Serializer):
    """只接收连接编号和仓库编码，本阶段查询固定第一页。"""

    connection_id = serializers.IntegerField(min_value=1, max_value=2**63 - 1)
    warehouse_code = serializers.CharField(max_length=100)

    def validate(self, attrs):
        """拦住重复或未开放的查询参数，避免前端以为分页或过滤已生效。"""
        if self.initial_data.keys() - self.fields.keys():
            raise serializers.ValidationError("当前只支持按连接和仓库查询库存第一页。")
        if isinstance(self.initial_data, QueryDict):
            for field in self.fields:
                if len(self.initial_data.getlist(field)) != 1:
                    raise serializers.ValidationError({field: "同一参数只能传一次。"})
        return attrs
