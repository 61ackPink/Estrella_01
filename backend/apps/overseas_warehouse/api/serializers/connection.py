"""
-*- coding: utf-8 -*-
@File  : connection.py
@Author: 61ackPink
@Time  : 2026/11/30
@Desc  : 校验连接写入参数并整理安全响应
"""

from collections.abc import Mapping

from rest_framework import serializers

from apps.overseas_warehouse.models import OverseasWarehouseConnection


class ConnectionInfoSerializer(serializers.ModelSerializer):
    """统一规定连接列表、详情和保存结果可以返回的字段。"""
    credentials_configured = serializers.SerializerMethodField()

    class Meta:
        model = OverseasWarehouseConnection
        fields = ("id", "name", "provider_code", "is_active", "credentials_configured", "created_at", "updated_at")

    def get_credentials_configured(self, connection):
        """用凭据设置时间告诉页面是否已经保存过凭据。"""
        # 设置时间和密文一起写入，列表和详情只看时间就能判断是否已配置。
        return connection.credentials_configured_at is not None


class ConnectionReadSerializer(ConnectionInfoSerializer):
    """列表和详情额外展示网页账号是否已保存，由查询一次取出状态。"""

    web_account_configured = serializers.BooleanField(read_only=True)

    class Meta(ConnectionInfoSerializer.Meta):
        fields = (*ConnectionInfoSerializer.Meta.fields, "web_account_configured")


class CredentialField(serializers.CharField):
    """接收元仓签发的原始凭据字符串。"""
    def to_internal_value(self, data):
        """先挡住数字等非字符串输入，再做字符字段的校验。"""
        # DRF 的普通字符字段会接受数字，凭据必须按原来的字符串保存。
        if not isinstance(data, str):
            self.fail("invalid")
        return super().to_internal_value(data)


class ConnectionWriteSerializer(serializers.Serializer):
    """集中定义创建和编辑共有的字段及凭据配对规则。"""
    name = serializers.CharField(max_length=100)
    is_active = serializers.BooleanField(required=False)
    app_key = CredentialField(write_only=True, max_length=1024, trim_whitespace=False)
    app_secret = CredentialField(write_only=True, max_length=1024, trim_whitespace=False)

    def to_internal_value(self, data):
        """拒绝接口没有声明的字段，避免客户端以为这些字段也会被保存。"""
        if isinstance(data, Mapping) and data.keys() - self.fields.keys():
            # 未知字段名也是用户输入，错误里只返回固定提示。
            raise serializers.ValidationError({
                "non_field_errors": ["请求包含不支持的字段。"],
            })
        return super().to_internal_value(data)

    def validate(self, attrs):
        """检查两项凭据是否成对填写，并在缺少的那一项上提示。"""
        key_provided = bool(attrs.get("app_key", "").strip())
        secret_provided = bool(attrs.get("app_secret", "").strip())
        if key_provided != secret_provided:
            field = "app_secret" if key_provided else "app_key"
            raise serializers.ValidationError({field: "请同时填写 App Key 和 App Secret。"})
        return attrs


class ConnectionCreateSerializer(ConnectionWriteSerializer):
    """新建连接时校验服务商，并要求给齐一组凭据。"""
    provider_code = serializers.ChoiceField(
        choices=OverseasWarehouseConnection.Provider.choices,
        error_messages={"invalid_choice": "请选择支持的海外仓服务商。"},
    )

    def validate(self, attrs):
        """先检查凭据配对，再挡住两项都只填空格的情况。"""
        attrs = super().validate(attrs)
        if not attrs["app_key"].strip():
            raise serializers.ValidationError({
                "app_key": "请填写 App Key。",
                "app_secret": "请填写 App Secret。",
            })
        return attrs


class ConnectionUpdateSerializer(ConnectionWriteSerializer):
    """编辑时允许凭据留空，服务商编码也不在可编辑字段中。"""
    app_key = CredentialField(
        required=False, allow_blank=True, write_only=True, max_length=1024, trim_whitespace=False,
    )
    app_secret = CredentialField(
        required=False, allow_blank=True, write_only=True, max_length=1024, trim_whitespace=False,
    )
