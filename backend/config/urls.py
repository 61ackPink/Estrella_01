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

    # 图片资源模块
    path("api/assets/", include("apps.assets.api.urls")),

    # 商品模块
    path("api/products/", include("apps.products.api.urls")),

    # 海外仓接入
    path("api/overseas-warehouse/", include("apps.overseas_warehouse.api.urls")),
    # 新版库存
    path("api/inventory/", include("apps.inventory.api.urls")),
    # 旧版库存和组合查询
    path("api/inventory-old/", include("apps.inventory_old.api.urls")),

    # 三方数据集成模块
    path("api/integrations/", include("apps.integrations.api.urls")),

    # 仓库管理
    path("api/warehouse/", include("apps.warehouse.api.urls")),
]

# 只有使用本地存储时才由 Django 提供上传文件。
if (
    settings.DEBUG
    and settings.STORAGE_PROVIDER == "local"
):
    urlpatterns += static(
        settings.MEDIA_URL,
        document_root=settings.MEDIA_ROOT,
    )
