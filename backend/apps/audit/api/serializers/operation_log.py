"""
-*- coding: utf-8 -*-
@File  : operation_log.py
@Author: 61ackPink
@Time  : 2026/11/11
@Desc  : 操作日志查询参数和返回内容
"""

from rest_framework import serializers

from apps.audit.services import (
    build_operation_log_batch_summary,
    build_operation_log_presentation,
    get_operation_log_module_name,
)


class OperationLogQuerySerializer(serializers.Serializer):
    """检查操作日志列表查询参数。"""

    class Relation:
        """用户与操作日志的关系筛选。"""

        ALL = "all"
        TARGET = "target"
        OPERATOR = "operator"

    keyword = serializers.CharField(
        max_length=100,
        required=False,
        allow_blank=True,
        trim_whitespace=True,
    )
    module = serializers.CharField(
        max_length=50,
        required=False,
    )
    action = serializers.CharField(
        max_length=100,
        required=False,
    )
    batch_id = serializers.UUIDField(
        required=False,
        error_messages={
            "invalid": "批次编号格式不正确。",
        },
    )
    collapse_batches = serializers.BooleanField(
        required=False,
        default=False,
    )
    result = serializers.ChoiceField(
        choices=["success", "failed"],
        required=False,
    )
    operator_id = serializers.CharField(
        max_length=100,
        required=False,
    )
    target_type = serializers.CharField(
        max_length=50,
        required=False,
    )
    target_id = serializers.CharField(
        max_length=100,
        required=False,
    )
    related_user_id = serializers.CharField(
        max_length=100,
        required=False,
    )
    relation = serializers.ChoiceField(
        choices=[Relation.ALL, Relation.TARGET, Relation.OPERATOR],
        required=False,
        default=Relation.ALL,
    )
    start_time = serializers.DateTimeField(required=False)
    end_time = serializers.DateTimeField(required=False)

    def validate(self, attrs):
        """检查组合查询条件。"""
        batch_id = attrs.get("batch_id")

        if batch_id and batch_id.version != 4:
            raise serializers.ValidationError(
                {
                    "batch_id": "批次编号必须是 UUID v4。",
                }
            )

        if (
            "relation" in self.initial_data
            and not attrs.get("related_user_id")
        ):
            raise serializers.ValidationError(
                {
                    "relation": "筛选用户关系时必须提供用户编号。",
                }
            )

        start_time = attrs.get("start_time")
        end_time = attrs.get("end_time")

        if start_time and end_time and start_time > end_time:
            raise serializers.ValidationError(
                {
                    "end_time": "结束时间不能早于开始时间。",
                }
            )

        return attrs


class OperationLogListSerializer(serializers.Serializer):
    """操作日志列表显示的信息。"""

    id = serializers.IntegerField(read_only=True)
    operator_id_snapshot = serializers.CharField(read_only=True)
    operator_username = serializers.CharField(read_only=True)
    operator_nickname = serializers.CharField(read_only=True)
    operator_role_name = serializers.CharField(read_only=True)
    operator_avatar = serializers.ImageField(
        source="operator.avatar",
        read_only=True,
        allow_null=True,
    )
    module = serializers.CharField(read_only=True)
    module_name = serializers.SerializerMethodField()
    action = serializers.CharField(read_only=True)
    action_name = serializers.CharField(read_only=True)
    target_type = serializers.CharField(read_only=True)
    target_id = serializers.CharField(read_only=True)
    target_name = serializers.CharField(read_only=True)
    summary = serializers.CharField(read_only=True)
    presentation = serializers.SerializerMethodField()
    result = serializers.CharField(read_only=True)
    failure_code = serializers.CharField(read_only=True)
    failure_message = serializers.CharField(read_only=True)
    batch_id = serializers.UUIDField(
        read_only=True,
        allow_null=True,
    )
    created_at = serializers.DateTimeField(read_only=True)

    def get_presentation(self, obj):
        """返回供前端拼接和语义化高亮的展示结构。"""
        return build_operation_log_presentation(obj)

    def get_module_name(self, obj):
        """返回所属业务模块的展示名称。"""
        return get_operation_log_module_name(obj)


class OperationLogDetailSerializer(OperationLogListSerializer):
    """操作日志详情显示的信息。"""

    changes = serializers.JSONField(read_only=True)
    ip_address = serializers.IPAddressField(
        read_only=True,
        allow_null=True,
    )
    request_method = serializers.CharField(read_only=True)
    request_path = serializers.CharField(read_only=True)
    request_id = serializers.CharField(read_only=True)


class OperationLogBatchSummarySerializer(serializers.Serializer):
    """折叠后的操作日志批次摘要。"""

    record_type = serializers.CharField(read_only=True)
    record_key = serializers.CharField(read_only=True)
    latest_log_id = serializers.IntegerField(read_only=True)
    batch_id = serializers.UUIDField(
        source="latest_log.batch_id",
        read_only=True,
    )
    operator_id_snapshot = serializers.CharField(
        source="latest_log.operator_id_snapshot",
        read_only=True,
    )
    operator_username = serializers.CharField(
        source="latest_log.operator_username",
        read_only=True,
    )
    operator_nickname = serializers.CharField(
        source="latest_log.operator_nickname",
        read_only=True,
    )
    operator_role_name = serializers.CharField(
        source="latest_log.operator_role_name",
        read_only=True,
    )
    operator_avatar = serializers.ImageField(
        source="latest_log.operator.avatar",
        read_only=True,
        allow_null=True,
    )
    module = serializers.CharField(
        source="latest_log.module",
        read_only=True,
    )
    module_name = serializers.SerializerMethodField()
    action = serializers.CharField(
        source="latest_log.action",
        read_only=True,
    )
    action_name = serializers.CharField(
        source="latest_log.action_name",
        read_only=True,
    )
    summary = serializers.SerializerMethodField()
    batch_result = serializers.SerializerMethodField()
    total_count = serializers.IntegerField(read_only=True)
    success_count = serializers.IntegerField(read_only=True)
    failed_count = serializers.IntegerField(read_only=True)
    started_at = serializers.DateTimeField(read_only=True)
    finished_at = serializers.DateTimeField(read_only=True)
    created_at = serializers.DateTimeField(
        source="finished_at",
        read_only=True,
    )

    def get_module_name(self, obj):
        """沿用单项日志的模块中文名称。"""
        return get_operation_log_module_name(obj["latest_log"])

    def get_summary(self, obj):
        """根据实时聚合数量生成批次摘要。"""
        return build_operation_log_batch_summary(
            action_name=obj["latest_log"].action_name,
            total_count=obj["total_count"],
            success_count=obj["success_count"],
            failed_count=obj["failed_count"],
        )

    def get_batch_result(self, obj):
        """区分全部成功、全部失败和部分成功。"""
        if obj["failed_count"] == 0:
            return "success"
        if obj["success_count"] == 0:
            return "failed"
        return "partial"
