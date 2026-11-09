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

from apps.dashboard.services import get_dashboard_summary
from common.api.responses import CustomResponse


class DashboardSummaryView(APIView):
    """返回仪表盘汇总数据。"""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        """统计用户、角色、页面和操作权限数量。"""
        return CustomResponse(
            data=get_dashboard_summary(request.user),
            message="获取仪表盘数据成功。",
            status=status.HTTP_200_OK,
        )
