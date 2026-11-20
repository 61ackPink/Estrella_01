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
    OperationLogDetailSerializer,
    OperationLogListSerializer,
    OperationLogQuerySerializer,
)
from apps.audit.models import OperationLog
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

        logs = logs.order_by("-created_at", "-id")
        paginator = StandardPageNumberPagination()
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
