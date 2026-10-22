"""Estrella 后端项目总路由。"""

from django.urls import include, path


urlpatterns = [
    # 用户模块
    path(
        "api/users/",
        include("apps.users.api.urls"),
    ),
]