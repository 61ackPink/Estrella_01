"""
-*- coding: utf-8 -*-
@File  : warehouse_sync.py
@Author: 61ackPink
@Time  : 2026/11/28
@Desc  : 定义仓库同步预览的返回字段
"""

from rest_framework import serializers

from apps.inventory.services.warehouse_sync import PREVIEW_STATUSES


class WarehouseSyncPreviewRowSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=PREVIEW_STATUSES)
    warehouse_code = serializers.CharField()
    warehouse_name = serializers.CharField(allow_null=True)
    source_id = serializers.IntegerField(allow_null=True)
    current_warehouse_code = serializers.CharField(allow_null=True)
    group_site_code = serializers.CharField(allow_null=True)
    erp_site_code = serializers.CharField(allow_null=True)
    current_external_site_code = serializers.CharField(allow_null=True)
    current_site_id = serializers.IntegerField(allow_null=True)
    current_site_name = serializers.CharField(allow_null=True)


class WarehouseSyncPreviewSerializer(serializers.Serializer):
    connection_id = serializers.IntegerField()
    provider_id = serializers.IntegerField()
    previewed_at = serializers.DateTimeField()
    summary = serializers.DictField(child=serializers.IntegerField())
    warehouses = WarehouseSyncPreviewRowSerializer(many=True)
