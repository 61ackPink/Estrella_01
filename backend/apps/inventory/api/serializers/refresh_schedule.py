"""
-*- coding: utf-8 -*-
@File  : refresh_schedule.py
@Author: 61ackPink
@Time  : 2026/11/29
@Desc  : 检查旧库存刷新计划的参数和返回字段
"""

from rest_framework import serializers

from apps.inventory.models import InventoryRefreshSchedule
from apps.overseas_warehouse.api.serializers.base import ConfigurationWriteSerializer


class RefreshScheduleUpdateSerializer(ConfigurationWriteSerializer):
    is_enabled = serializers.BooleanField(required=False)
    interval_minutes = serializers.IntegerField(min_value=1, max_value=32767, required=False)


class RefreshScheduleInfoSerializer(serializers.ModelSerializer):
    class Meta:
        model = InventoryRefreshSchedule
        fields = (
            "source_id", "is_enabled", "interval_minutes", "next_run_at", "retry_count",
            "last_status", "last_started_at", "last_finished_at", "last_failure_code",
        )
