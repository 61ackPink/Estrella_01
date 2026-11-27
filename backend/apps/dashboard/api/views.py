"""
-*- coding: utf-8 -*-
@File  : views.py
@Author: 61ackPink
@Time  : 2026/11/09
@Desc  : 仪表盘接口
"""

from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from apps.dashboard.services import (
    get_dashboard_overview,
    get_product_dashboard,
    get_system_dashboard,
)
from common.api.responses import CustomResponse


class DashboardOverviewView(APIView):
    """返回各业务模块的少量核心指标。"""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        """返回当前用户有权查看的综合摘要。"""
        return CustomResponse(
            data=get_dashboard_overview(request.user),
            message="获取综合总览成功。",
            status=status.HTTP_200_OK,
        )


class SystemDashboardView(APIView):
    """返回系统管理模块的完整统计。"""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        """返回当前用户有权查看的系统统计。"""
        return CustomResponse(
            data=get_system_dashboard(request.user),
            message="获取系统仪表盘成功。",
            status=status.HTTP_200_OK,
        )


class ProductDashboardView(APIView):
    """按当前用户权限返回商品面板的各项统计。"""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        return CustomResponse(
            data=get_product_dashboard(request.user),
            message="获取商品仪表盘成功。",
            status=status.HTTP_200_OK,
        )
