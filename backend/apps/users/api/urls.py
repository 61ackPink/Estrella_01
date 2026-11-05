"""
-*- coding: utf-8 -*-
@File  : urls.py
@Author: 61ackPink
@Time  : 2026/10/22
@Desc  : 用户模块 API 路由
"""

from django.urls import path

from apps.users.api.views import (
    UserLoginView,
    UserRegisterView,
    CurrentUserView,
    TokenRefreshView,
    UserLogoutView,
    PasswordChangeView,
    UserReviewView,
    UserManageListView,
    UserManageDetailView,
)

app_name = "users"

urlpatterns = [
    # 用户注册
    path("register/", UserRegisterView.as_view(), name="register"),

    # 用户登录
    path("login/", UserLoginView.as_view(), name="login"),

    # 当前登录用户
    path("me/", CurrentUserView.as_view(), name="current-user"),

    # 刷新Access Token    
    path("token/refresh/", TokenRefreshView.as_view(), name="token-refresh"),

    # 用户退出登录
    path("logout/", UserLogoutView.as_view(), name="logout"),

    # 修改密码
    path("password/change/", PasswordChangeView.as_view(), name="password-change"),

    # 查看用户列表
    path("manage/", UserManageListView.as_view(), name="manage-user-list"),

    # 审核用户
    path("manage/<int:user_id>/review/", UserReviewView.as_view(), name="review-user"),

    # 修改或删除用户
    path("manage/<int:user_id>/", UserManageDetailView.as_view(), name="manage-user-detail"),
]
