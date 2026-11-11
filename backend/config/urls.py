"""Estrella 后端项目总路由。"""

from django.conf import settings
from django.conf.urls.static import static
from django.urls import include, path

urlpatterns = [
    # 用户模块
    path("api/users/", include("apps.users.api.urls")),

    # 权限管理模块
    path("api/rbac/", include("apps.rbac.api.urls")),

    # 仪表盘模块
    path("api/dashboard/", include("apps.dashboard.api.urls")),

    # 操作日志模块
    path("api/audit/", include("apps.audit.api.urls")),
]

# 本地开发时可以直接访问上传的文件
if settings.DEBUG:
    urlpatterns += static(
        settings.MEDIA_URL,
        document_root=settings.MEDIA_ROOT,
    )
