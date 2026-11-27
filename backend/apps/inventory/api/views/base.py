"""
-*- coding: utf-8 -*-
@File  : base.py
@Author: 61ackPink
@Time  : 2026/11/27
@Desc  : 库存查询视图共用的权限、分页和错误处理
"""

from django.http import HttpResponse
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from apps.inventory.erp.errors import ERPConnectionError
from apps.rbac.permissions import HasRBACPermission
from common.api.pagination import StandardPageNumberPagination
from common.api.responses import CustomResponse


class CanViewStockForExport(HasRBACPermission):
    permission_map = {"POST": "inventory.view"}


def stock_excel_response(content, *, filename, version):
    response = HttpResponse(
        content,
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    response["Cache-Control"] = "private, no-store"
    response["X-Export-Version"] = version
    return response


class StockReadView(APIView):
    permission_classes = [IsAuthenticated, HasRBACPermission]
    permission_map = {"GET": "inventory.view"}

    def paginated_response(self, request, queryset, serializer, **serializer_options):
        paginator = StandardPageNumberPagination()
        page = paginator.paginate_queryset(queryset, request, view=self)
        return paginator.get_paginated_response(serializer(page, many=True, **serializer_options).data)

    def handle_exception(self, exc):
        if isinstance(exc, ERPConnectionError):
            return CustomResponse(
                data={"code": exc.code}, message=str(exc), status=exc.status_code,
            )
        return super().handle_exception(exc)
