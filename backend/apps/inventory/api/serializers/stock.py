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


class WarehouseStockQuerySerializer(serializers.Serializer):
    """校验整仓查询需要的连接编号和仓库编码。"""

    connection_id = serializers.IntegerField(min_value=1, max_value=2**63 - 1)
    warehouse_code = serializers.CharField(max_length=100)
    unsupported_parameters = "整仓库存查询只支持连接和仓库。"

    def to_internal_value(self, data):
        """先检查查询参数，再交给字段校验类型、范围和默认值。"""
        if isinstance(data, QueryDict):
            for field, values in data.lists():
                if len(values) > 1:
                    raise serializers.ValidationError({field: "同一参数只能传一次。"})
            # 保留手动传入的空值，确保错误输入不会被当成没传。
            data = data.dict()
        if isinstance(data, dict) and data.keys() - self.fields.keys():
            # 参数整体报错也要给序列化器一个字典，才能按项目格式返回 400。
            raise serializers.ValidationError({
                api_settings.NON_FIELD_ERRORS_KEY: [self.unsupported_parameters],
            })
        return super().to_internal_value(data)


class StockPageQuerySerializer(WarehouseStockQuerySerializer):
    """在选仓参数外接收页码，每页条数沿用项目通用设置。"""

    page = serializers.IntegerField(min_value=1, max_value=2**31 - 1, default=1)
    page_size = serializers.IntegerField(
        min_value=1, max_value=StandardPageNumberPagination.max_page_size,
        default=StandardPageNumberPagination.page_size,
    )
    unsupported_parameters = "库存查询只支持连接、仓库、页码和每页条数。"


class BundleDetailQuerySerializer(WarehouseStockQuerySerializer):
    """组合详情除连接和仓库外，还需要列表里的本地组合 ID。"""

    bundle_id = serializers.IntegerField(min_value=1, max_value=2**63 - 1)
    unsupported_parameters = "组合详情只支持连接、仓库和组合 ID。"
