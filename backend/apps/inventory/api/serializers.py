"""
-*- coding: utf-8 -*-
@File  : serializers.py
@Author: 61ackPink
@Time  : 2026/11/27
@Desc  : 校验服务商和站点请求并输出配置资料
"""

from rest_framework import serializers

from apps.inventory.models import (
    InventoryConnection,
    InventoryProvider,
    InventorySite,
    code_validator,
    country_code_validator,
)


class ProviderInfoSerializer(serializers.ModelSerializer):
    class Meta:
        model = InventoryProvider
        fields = ("id", "code", "name", "is_active", "created_at", "updated_at")


class SiteInfoSerializer(serializers.ModelSerializer):
    class Meta:
        model = InventorySite
        fields = (
            "id", "provider_id", "code", "name", "country_code",
            "is_active", "created_at", "updated_at",
        )


class ConfigurationWriteSerializer(serializers.Serializer):
    def validate(self, attrs):
        unsupported = set(self.initial_data) - self.fields.keys()
        if unsupported:
            raise serializers.ValidationError({
                field: ["该字段不支持写入。"] for field in sorted(unsupported)
            })
        if not attrs:
            raise serializers.ValidationError("请至少提交一个可修改字段。")
        return attrs


class ProviderCreateSerializer(ConfigurationWriteSerializer):
    code = serializers.CharField(max_length=50, validators=[code_validator])
    name = serializers.CharField(max_length=100)
    is_active = serializers.BooleanField(default=True)


class SiteCreateSerializer(ProviderCreateSerializer):
    provider_id = serializers.PrimaryKeyRelatedField(
        source="provider", queryset=InventoryProvider.objects.all(),
    )
    country_code = serializers.CharField(max_length=2, validators=[country_code_validator])


class ProviderUpdateSerializer(ConfigurationWriteSerializer):
    name = serializers.CharField(max_length=100, required=False)
    is_active = serializers.BooleanField(required=False)


class SiteUpdateSerializer(ProviderUpdateSerializer):
    country_code = serializers.CharField(
        max_length=2, validators=[country_code_validator], required=False,
    )


class ProviderQuerySerializer(serializers.Serializer):
    keyword = serializers.CharField(max_length=100, required=False, allow_blank=True)
    is_active = serializers.BooleanField(required=False)


class SiteQuerySerializer(ProviderQuerySerializer):
    provider_id = serializers.IntegerField(min_value=1, required=False)
    country_code = serializers.CharField(
        max_length=2, validators=[country_code_validator], required=False,
    )


class ConnectionInfoSerializer(serializers.ModelSerializer):
    class Meta:
        model = InventoryConnection
        fields = (
            "id", "provider_id", "code", "name", "adapter", "credential_profile",
            "is_active", "created_at", "updated_at",
        )


class ConnectionCreateSerializer(ProviderCreateSerializer):
    provider_id = serializers.PrimaryKeyRelatedField(
        source="provider", queryset=InventoryProvider.objects.all(),
    )
    adapter = serializers.ChoiceField(choices=InventoryConnection.Adapter.values)
    credential_profile = serializers.CharField(max_length=32, validators=[code_validator])


class ConnectionUpdateSerializer(ProviderUpdateSerializer):
    credential_profile = serializers.CharField(
        max_length=32, validators=[code_validator], required=False,
    )


class ConnectionQuerySerializer(ProviderQuerySerializer):
    provider_id = serializers.IntegerField(min_value=1, required=False)
    adapter = serializers.ChoiceField(choices=InventoryConnection.Adapter.values, required=False)
