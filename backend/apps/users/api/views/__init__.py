"""
-*- coding: utf-8 -*-
@File  : __init__.py
@Author: 61ackPink
@Time  : 2026/10/23
@Desc  : 用户模块API视图统一导出
"""

from apps.users.api.views.login import UserLoginView
from apps.users.api.views.register import UserRegisterView
from apps.users.api.views.current_user import CurrentUserView
from apps.users.api.views.token_refresh import TokenRefreshView
from apps.users.api.views.logout import UserLogoutView
from apps.users.api.views.password_change import PasswordChangeView
from apps.users.api.views.user_review import UserReviewView
from apps.users.api.views.user_manage import UserManageListView
from apps.users.api.views.user_manage import (
    UserManageDetailView,
    UserManageListView,
)

__all__ = [
    "UserLoginView",
    "UserRegisterView",
    "CurrentUserView",
    "TokenRefreshView",
    "UserLogoutView",
    "PasswordChangeView",

    "UserReviewView",
    "UserManageListView",

    "UserManageDetailView",
]
