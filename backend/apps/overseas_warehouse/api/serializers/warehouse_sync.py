"""
-*- coding: utf-8 -*-
@File  : warehouse_sync.py
@Author: 61ackPink
@Time  : 2026/11/28
@Desc  : 定义仓库同步预览的返回字段
"""

from rest_framework import serializers

from apps.overseas_warehouse.services.warehouse_sync import ALLOWED_ACTIONS, PREVIEW_STATUSES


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
    current_is_active = serializers.BooleanField(allow_null=True)


class WarehouseSyncPreviewSerializer(serializers.Serializer):
    connection_id = serializers.IntegerField()
    provider_id = serializers.IntegerField()
    previewed_at = serializers.DateTimeField()
    summary = serializers.DictField(child=serializers.IntegerField())
    warehouses = WarehouseSyncPreviewRowSerializer(many=True)
    preview_token = serializers.CharField()


class WarehouseSyncActionSerializer(serializers.Serializer):
    warehouse_code = serializers.CharField(max_length=100)
    action = serializers.ChoiceField(choices=tuple(dict.fromkeys(ALLOWED_ACTIONS.values())))
    site_id = serializers.IntegerField(min_value=1, required=False)

    def validate(self, attrs):
        if (attrs["action"] in {"register", "bind_site"}) != ("site_id" in attrs):
            raise serializers.ValidationError({"site_id": ["登记和绑定仓库需要指定平台站点。"]})
        return attrs


class WarehouseSyncConfirmSerializer(serializers.Serializer):
    preview_token = serializers.CharField(max_length=1000)
    actions = WarehouseSyncActionSerializer(many=True, allow_empty=False)

    def validate_actions(self, actions):
        codes = {action["warehouse_code"].casefold() for action in actions}
        if len(codes) != len(actions):
            raise serializers.ValidationError("同一个仓库每次只能选择一种操作。")
        return actions
