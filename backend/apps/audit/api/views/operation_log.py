"""
-*- coding: utf-8 -*-
@File  : operation_log.py
@Author: 61ackPink
@Time  : 2026/11/11
@Desc  : 操作日志查询接口
"""

from django.db.models import Q
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from apps.audit.api.serializers import (
    OperationLogBatchSummarySerializer,
    OperationLogDetailSerializer,
    OperationLogListSerializer,
    OperationLogQuerySerializer,
)
from apps.audit.models import OperationLog
from apps.audit.services import build_collapsed_operation_log_groups
from apps.rbac.permissions import HasRBACPermission
from common.api.pagination import StandardPageNumberPagination
from common.api.responses import CustomResponse


class OperationLogListView(APIView):
    """筛选并分页查看操作日志。"""

    permission_classes = [
        IsAuthenticated,
        HasRBACPermission,
    ]
    permission_map = {
        "GET": "audit_logs.view",
    }

    def get(self, request):
        """返回操作日志列表。"""
        query_serializer = OperationLogQuerySerializer(
            data=request.query_params,
        )
        query_serializer.is_valid(raise_exception=True)
        query = query_serializer.validated_data

        logs = OperationLog.objects.select_related("operator")
        keyword = query.get("keyword", "")

        if keyword:
            logs = logs.filter(
                Q(operator_username__icontains=keyword)
                | Q(operator_nickname__icontains=keyword)
                | Q(target_name__icontains=keyword)
                | Q(summary__icontains=keyword)
            )

        for field in [
            "module",
            "action",
            "batch_id",
            "result",
            "target_type",
            "target_id",
        ]:
            value = query.get(field)

            if value:
                logs = logs.filter(**{field: value})

        operator_id = query.get("operator_id")

        if operator_id:
            logs = logs.filter(
                operator_id_snapshot=operator_id,
            )

        related_user_id = query.get("related_user_id")
        relation = query.get(
            "relation",
            OperationLogQuerySerializer.Relation.ALL,
        )

        if related_user_id:
            operator_filter = Q(
                operator_id_snapshot=related_user_id,
            )
            target_filter = Q(
                target_type="user",
                target_id=related_user_id,
            )

            if relation == OperationLogQuerySerializer.Relation.OPERATOR:
                logs = logs.filter(operator_filter)
            elif relation == OperationLogQuerySerializer.Relation.TARGET:
                logs = logs.filter(target_filter)
            else:
                logs = logs.filter(
                    operator_filter | target_filter,
                )

        start_time = query.get("start_time")
        end_time = query.get("end_time")

        if start_time:
            logs = logs.filter(created_at__gte=start_time)

        if end_time:
            logs = logs.filter(created_at__lte=end_time)

        paginator = StandardPageNumberPagination()

        if query["collapse_batches"]:
            return self._get_collapsed_response(
                logs=logs,
                request=request,
                paginator=paginator,
            )

        logs = logs.order_by("-created_at", "-id")
        page_logs = paginator.paginate_queryset(
            logs,
            request,
            view=self,
        )

        return paginator.get_paginated_response(
            OperationLogListSerializer(
                page_logs,
                many=True,
            ).data,
        )

    def _get_collapsed_response(self, *, logs, request, paginator):
        """返回批次摘要和普通日志组成的混合时间线。"""
        groups = build_collapsed_operation_log_groups(logs)
        page_groups = paginator.paginate_queryset(
            groups,
            request,
            view=self,
        )

        # 分组查询只返回统计值。这里一次性取出每组最新日志，
        # 用它补齐操作人和动作名称，避免逐组查询造成 N+1。
        latest_logs = OperationLog.objects.select_related(
            "operator",
        ).filter(
            id__in=[group["latest_log_id"] for group in page_groups],
        )
        latest_log_map = {
            operation_log.pk: operation_log
            for operation_log in latest_logs
        }

        results = []
        for group in page_groups:
            latest_log = latest_log_map[group["latest_log_id"]]

            if latest_log.batch_id is None:
                # 没有批次编号的历史日志仍使用原来的列表结构，
                # 仅增加类型和稳定键供前端识别混合时间线。
                item = dict(
                    OperationLogListSerializer(latest_log).data,
                )
                item.update(
                    {
                        "record_type": "single",
                        "record_key": f"single:{latest_log.pk}",
                    }
                )
                results.append(item)
                continue

            batch_group = {
                **group,
                "record_type": "batch",
                "record_key": self._build_batch_record_key(latest_log),
                "latest_log": latest_log,
            }
            results.append(
                OperationLogBatchSummarySerializer(batch_group).data,
            )

        return paginator.get_paginated_response(results)

    @staticmethod
    def _build_batch_record_key(operation_log):
        """生成与数据库分组条件一致的前端稳定键。"""
        return ":".join(
            [
                "batch",
                str(operation_log.batch_id),
                operation_log.operator_id_snapshot,
                operation_log.module,
                operation_log.action,
            ]
        )


class OperationLogDetailView(APIView):
    """查看一条操作日志的完整信息。"""

    permission_classes = [
        IsAuthenticated,
        HasRBACPermission,
    ]
    permission_map = {
        "GET": "audit_logs.view",
    }

    def get(self, request, log_id):
        """返回操作日志详情。"""
        operation_log = get_object_or_404(
            OperationLog.objects.select_related("operator"),
            pk=log_id,
        )

        return CustomResponse(
            data=OperationLogDetailSerializer(
                operation_log,
            ).data,
            message="获取操作日志成功。",
            status=status.HTTP_200_OK,
        )
