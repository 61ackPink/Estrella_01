"""
-*- coding: utf-8 -*-
@File  : stock.py
@Author: 61ackPink
@Time  : 2026/11/27
@Desc  : 检查仓库及库存明细查询并整理返回字段
"""

from rest_framework import serializers

class StockSourceSelectionSerializer(serializers.Serializer):
    source_id = serializers.IntegerField(min_value=1)


class LiveProductDetailQuerySerializer(StockSourceSelectionSerializer):
    external_sku = serializers.CharField(max_length=200)


class LiveStockQuerySerializer(StockSourceSelectionSerializer):
    external_sku = serializers.CharField(max_length=200, required=False)
    page = serializers.IntegerField(min_value=1, max_value=2000, default=1)
    page_size = serializers.IntegerField(min_value=1, max_value=100, default=20)


class LiveStockRowSerializer(serializers.Serializer):
    external_sku = serializers.CharField()
    product_name = serializers.CharField(allow_null=True)
    image_url = serializers.CharField(allow_null=True)
    external_site_code = serializers.SerializerMethodField()
    # 数量按原精度输出文本，没值就是 null，前端可以区分它和零。
    total = serializers.CharField(allow_null=True)
    available = serializers.CharField(allow_null=True)
    waiting_for_shelf = serializers.CharField(allow_null=True)
    preparing = serializers.CharField(allow_null=True)
    transferring = serializers.CharField(allow_null=True)

    def get_external_site_code(self, record):
        return record.site_code or None


class LiveStockPageSerializer(serializers.Serializer):
    source_id = serializers.IntegerField()
    warehouse_code = serializers.CharField()
    data_source = serializers.CharField()
    failure_code = serializers.CharField(allow_null=True)
    snapshot_id = serializers.IntegerField(allow_null=True)
    fetched_at = serializers.CharField()
    count = serializers.IntegerField()
    page = serializers.IntegerField()
    page_size = serializers.IntegerField()
    total_pages = serializers.IntegerField()
    results = LiveStockRowSerializer(many=True)


class ProductSpecificationsSerializer(serializers.Serializer):
    length = serializers.CharField(allow_null=True)
    width = serializers.CharField(allow_null=True)
    height = serializers.CharField(allow_null=True)
    weight = serializers.CharField(allow_null=True)
    package_length = serializers.CharField(allow_null=True)
    package_width = serializers.CharField(allow_null=True)
    package_height = serializers.CharField(allow_null=True)
    package_weight = serializers.CharField(allow_null=True)


class ERPProductSerializer(serializers.Serializer):
    external_sku = serializers.CharField()
    name = serializers.CharField(allow_null=True)
    english_name = serializers.CharField(allow_null=True)
    model = serializers.CharField(allow_null=True)
    unit = serializers.CharField(allow_null=True)
    images = serializers.ListField(child=serializers.CharField())
    specifications = ProductSpecificationsSerializer()


class LiveProductDetailSerializer(serializers.Serializer):
    product = ERPProductSerializer()
    product_fetched_at = serializers.CharField()
    stock = LiveStockPageSerializer()

