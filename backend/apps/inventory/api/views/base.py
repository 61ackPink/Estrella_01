"""
-*- coding: utf-8 -*-
@File  : base.py
@Author: 61ackPink
@Time  : 2026/11/27
@Desc  : 库存查询共用的权限和 ERP 错误处理
"""

from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from apps.overseas_warehouse.providers.contracts.errors import ERPConnectionError
from apps.rbac.permissions import HasRBACPermission
from common.api.responses import CustomResponse


class StockReadView(APIView):
    permission_classes = [IsAuthenticated, HasRBACPermission]
    permission_map = {"GET": "inventory.view"}

    def handle_exception(self, exc):
        if isinstance(exc, ERPConnectionError):
            return CustomResponse(
                data={"code": exc.code}, message=str(exc), status=exc.status_code,
            )
        return super().handle_exception(exc)
