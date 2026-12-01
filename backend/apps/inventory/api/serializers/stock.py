"""
-*- coding: utf-8 -*-
@File  : stock.py
@Author: 61ackPink
@Time  : 2026/12/01
@Desc  : 校验单仓库存查询参数
"""

from django.http import QueryDict
from rest_framework import serializers
from rest_framework.settings import api_settings

from common.api.pagination.page_number import StandardPageNumberPagination


class StockQuerySerializer(serializers.Serializer):
    """校验所选仓库和要查的页码，分页大小沿用项目通用设置。"""

    connection_id = serializers.IntegerField(min_value=1, max_value=2**63 - 1)
    warehouse_code = serializers.CharField(max_length=100)
    page = serializers.IntegerField(min_value=1, max_value=2**31 - 1, default=1)
    page_size = serializers.IntegerField(
        min_value=1, max_value=StandardPageNumberPagination.max_page_size,
        default=StandardPageNumberPagination.page_size,
    )

    def to_internal_value(self, data):
        """先检查查询参数，再交给字段校验类型、范围和默认值。"""
        if isinstance(data, QueryDict):
            for field, values in data.lists():
                if len(values) > 1:
                    raise serializers.ValidationError({field: "同一参数只能传一次。"})
            # 保留空字符串，让 page= 报错。只有没传 page 才默认查第一页。
            data = data.dict()
        if isinstance(data, dict) and data.keys() - self.fields.keys():
            # 参数整体报错也要给序列化器一个字典，才能按项目格式返回 400。
            raise serializers.ValidationError({
                api_settings.NON_FIELD_ERRORS_KEY: ["库存查询只支持连接、仓库、页码和每页条数。"],
            })
        return super().to_internal_value(data)
