"""
-*- coding: utf-8 -*-
@File  : base.py
@Author: 61ackPink
@Time : 2026/12/8 13:57
@Desc : 
"""
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from apps.rbac.permissions import HasRBACPermission


class RBACAPIView(APIView):
    """统一执行登录校验和角色权限校验。"""

    permission_classes = [IsAuthenticated, HasRBACPermission]