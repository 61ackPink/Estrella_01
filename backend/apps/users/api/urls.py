"""
-*- coding: utf-8 -*-
@File  : urls.py
@Author: 61ackPink
@Time  : 2026/10/22
@Desc  : 用户模块 API 路由
"""

from django.urls import path

from apps.users.api.views import UserRegisterView


app_name = "users"

urlpatterns = [
    # 注册
    path(
        "register/",
        UserRegisterView.as_view(),
        name="register",
    ),
]