"""
-*- coding: utf-8 -*-
@File  : init_rbac_permissions.py
@Author: 61ackPink
@Time  : 2026/11/22
@Desc  : 初始化RBAC系统权限
"""

from django.core.management.base import BaseCommand
from django.db import transaction

from apps.rbac.models import Page, Permission, RolePage


SYSTEM_DIRECTORY = {
    "name": "系统管理",
    "code": "system",
    "page_type": Page.Type.DIRECTORY,
    "route_path": "/settings",
    "icon": "setting",
    "component_key": None,
    "sort_order": 2,
    "is_visible": True,
    "is_active": True,
}

SYSTEM_PAGES = [
    {
        "name": "用户管理",
        "code": "system_user",
        "route_path": "/admin/users",
        "icon": "user",
        "component_key": "user-management",
        "sort_order": 1,
    },
    {
        "name": "角色管理",
        "code": "system_role",
        "route_path": "/admin/roles",
        "icon": "role",
        "component_key": "role-management",
        "sort_order": 2,
    },
    {
        "name": "页面管理",
        "code": "system_page",
        "route_path": "/admin/pages",
        "icon": "page",
        "component_key": "page-management",
        "sort_order": 3,
    },
    {
        "name": "操作权限管理",
        "code": "system_permission",
        "route_path": "/admin/permissions",
        "icon": "shield-lock",
        "component_key": "permission-management",
        "sort_order": 4,
    },
    {
        "name": "操作日志",
        "code": "system_audit",
        "route_path": "/admin/audit-logs",
        "icon": "history",
        "component_key": "audit-log-management",
        "sort_order": 5,
    },
]

PRODUCT_DIRECTORY = {
    "name": "商品管理",
    "code": "products",
    "page_type": Page.Type.DIRECTORY,
    "route_path": "/products",
    "icon": "product",
    "component_key": None,
    "sort_order": 1,
    "is_visible": True,
    "is_active": True,
}

PRODUCT_PAGES = [
    {
        "name": "商品主档",
        "code": "products_master",
        "route_path": "/products/master",
        "icon": "box-seam",
        "component_key": "product-management",
        "sort_order": 1,
        # 商品主档前端仍在开发，完成后再开放菜单。
        "is_visible": False,
    },
    {
        "name": "分类与标签",
        "code": "products_taxonomy",
        "route_path": "/products/taxonomy",
        "icon": "tags",
        "component_key": "product-taxonomy-management",
        "sort_order": 2,
        # 分类与标签前端尚未开发，只预留页面和权限数据。
        "is_visible": False,
    },
    {
        "name": "图片资源",
        "code": "products_asset",
        "route_path": "/products/assets",
        "icon": "image",
        "component_key": "asset-management",
        "sort_order": 3,
        # 图片资源前端已经交付，初始化数据必须与当前实际菜单状态一致。
        "is_visible": True,
    },
]

LEGACY_PRODUCT_PAGE_CODES = {
    "product_management": "products_master",
    "product_assets": "products_asset",
}

INVENTORY_DIRECTORY_CODE = "inventory"
INVENTORY_PAGES = [
    {
        "code": "inventory_stock",
        "name": "库存查询",
        "route_path": "/inventory/stock",
        "component_key": "inventory-management",
        "icon": "boxes",
        "sort_order": 1,
    },
    {
        "code": "inventory_settings",
        "name": "库存设置",
        "route_path": "/inventory/settings",
        "component_key": "inventory-settings-management",
        "icon": "gear",
        "sort_order": 2,
    },
]


SYSTEM_PERMISSIONS = [
    {
        "name": "查看角色",
        "code": "roles.view",
        "page_code": "system_role",
        "description": "查看角色列表和角色详情。",
    },
    {
        "name": "创建角色",
        "code": "roles.create",
        "page_code": "system_role",
        "description": "创建新的角色。",
    },
    {
        "name": "修改角色",
        "code": "roles.update",
        "page_code": "system_role",
        "description": "修改角色信息和启用状态。",
    },
    {
        "name": "删除角色",
        "code": "roles.delete",
        "page_code": "system_role",
        "description": "删除没有被用户使用的角色。",
    },
    {
        "name": "配置角色授权",
        "code": "roles.authorize",
        "page_code": "system_role",
        "description": "查看和保存角色的页面及操作权限。",
    },
    {
        "name": "查看页面",
        "code": "pages.view",
        "page_code": "system_page",
        "description": "查看页面列表、详情和页面树。",
    },
    {
        "name": "创建页面",
        "code": "pages.create",
        "page_code": "system_page",
        "description": "创建目录或普通页面。",
    },
    {
        "name": "修改页面",
        "code": "pages.update",
        "page_code": "system_page",
        "description": "修改页面信息和层级关系。",
    },
    {
        "name": "删除页面",
        "code": "pages.delete",
        "page_code": "system_page",
        "description": "删除没有被使用的页面。",
    },
    {
        "name": "查看操作权限",
        "code": "permissions.view",
        "page_code": "system_permission",
        "description": "查看操作权限列表和详情。",
    },
    {
        "name": "创建操作权限",
        "code": "permissions.create",
        "page_code": "system_permission",
        "description": "创建新的操作权限。",
    },
    {
        "name": "修改操作权限",
        "code": "permissions.update",
        "page_code": "system_permission",
        "description": "修改操作权限信息和启用状态。",
    },
    {
        "name": "删除操作权限",
        "code": "permissions.delete",
        "page_code": "system_permission",
        "description": "删除没有分配给角色的操作权限。",
    },
    {
        "name": "查看用户",
        "code": "users.view",
        "page_code": "system_user",
        "description": "查看用户列表。",
    },
    {
        "name": "审核用户",
        "code": "users.review",
        "page_code": "system_user",
        "description": "审核用户的注册申请。",
    },
    {
        "name": "修改用户",
        "code": "users.update",
        "page_code": "system_user",
        "description": "修改用户的状态和角色。",
    },
    {
        "name": "删除用户",
        "code": "users.delete",
        "page_code": "system_user",
        "description": "删除待审核或审核拒绝的用户。",
    },
    {
        "name": "查看操作日志",
        "code": "audit_logs.view",
        "page_code": "system_audit",
        "description": "查看系统操作日志列表和详情。",
    },
    {
        "name": "查看图片资源",
        "code": "assets.view",
        "page_code": "products_asset",
        "description": "查看图片资源列表和详情。",
    },
    {
        "name": "上传图片资源",
        "code": "assets.upload",
        "page_code": "products_asset",
        "description": "上传公共业务图片。",
    },
    {
        "name": "删除图片资源",
        "code": "assets.delete",
        "page_code": "products_asset",
        "description": "删除没有被业务引用的图片资源。",
    },
    {
        "name": "查看商品",
        "code": "products.view",
        "page_code": "products_master",
        "description": "查看商品、分类和标签。",
    },
    {
        "name": "创建商品",
        "code": "products.create",
        "page_code": "products_master",
        "description": "创建商品草稿并维护初始分类和标签。",
    },
    {
        "name": "修改商品",
        "code": "products.update",
        "page_code": "products_master",
        "description": "修改商品普通字段、分类、标签和图片关系。",
    },
    {
        "name": "修改商品状态",
        "code": "products.change_status",
        "page_code": "products_master",
        "description": "启用、停用或重新启用商品。",
    },
    {
        "name": "删除商品",
        "code": "products.delete",
        "page_code": "products_master",
        "description": "删除没有受保护业务关联的商品。",
    },
    {
        "name": "查看商品敏感资料",
        "code": "products.view_sensitive",
        "page_code": "products_master",
        "description": "查看商品采购成本、参考售价和采购信息。",
    },
    {
        "name": "修改商品敏感资料",
        "code": "products.update_sensitive",
        "page_code": "products_master",
        "description": "修改商品采购成本、参考售价和采购信息。",
    },
    {
        "name": "查看商品分类和标签",
        "code": "products_taxonomy.view",
        "page_code": "products_taxonomy",
        "description": "查看商品分类和标签列表及详情。",
    },
    {
        "name": "管理商品分类和标签",
        "code": "products.manage_taxonomy",
        "page_code": "products_taxonomy",
        "description": "创建、修改和删除商品分类与标签。",
    },
    {
        "name": "导入商品 Excel",
        "code": "products.import_excel",
        "page_code": "products_master",
        "description": "下载商品模板并执行商品 Excel 导入。",
    },
    {
        "name": "导出商品 Excel",
        "code": "products.export_excel",
        "page_code": "products_master",
        "description": "按授权范围导出商品 Excel。",
    },
    {
        "name": "查看商品附件",
        "code": "products.view_attachments",
        "page_code": "products_master",
        "description": "查看商品附件元数据。",
    },
    {
        "name": "访问商品附件",
        "code": "products.access_attachments",
        "page_code": "products_master",
        "description": "下载私有附件或打开外部下载链接。",
    },
    {
        "name": "管理商品附件",
        "code": "products.manage_attachments",
        "page_code": "products_master",
        "description": "上传、修改和删除商品附件。",
    },
    {
        "name": "查看库存",
        "code": "inventory.view",
        "page_code": "inventory_stock",
        "description": "查看库存并刷新已启用站点的数据。",
    },
    {
        "name": "导出库存 Excel",
        "code": "inventory.export_excel",
        "page_code": "inventory_stock",
        "description": "导出有权查看的库存数据。",
    },
    {
        "name": "管理库存商品映射",
        "code": "inventory.manage_mappings",
        "page_code": "inventory_stock",
        "description": "建立、解除或更改外部商品与内部商品的关联。",
    },
    {
        "name": "查看库存设置",
        "code": "inventory_settings.view",
        "page_code": "inventory_settings",
        "description": "查看库存配置的非敏感信息。",
    },
    {
        "name": "管理海外仓服务商和站点",
        "code": "inventory.manage_providers",
        "page_code": "inventory_settings",
        "description": "维护海外仓服务商、站点及其启停状态。",
    },
    {
        "name": "管理海外仓连接配置",
        "code": "inventory.manage_connections",
        "page_code": "inventory_settings",
        "description": "维护海外仓连接配置、凭据引用和仓库来源绑定。",
    },
    {
        "name": "测试海外仓连接",
        "code": "inventory.test_connections",
        "page_code": "inventory_settings",
        "description": "对已配置的海外仓连接执行连接测试。",
    },
]


class Command(BaseCommand):
    """初始化RBAC系统页面和操作权限。"""

    help = "创建或更新RBAC系统页面和操作权限。"

    def add_arguments(self, parser):
        parser.add_argument(
            "--inventory-only", action="store_true",
            help="只初始化库存页面和操作权限。",
        )

    @transaction.atomic
    def handle(self, *args, **options):
        """创建或更新系统页面和操作权限。"""
        inventory_only = options["inventory_only"]
        if inventory_only:
            pages, page_created_count, page_updated_count = {}, 0, 0
        else:
            pages, page_created_count, page_updated_count = self._initialize_system_and_product_pages()

        inventory_pages, inventory_created, inventory_updated = self._initialize_inventory_pages()
        pages.update(inventory_pages)
        page_created_count += inventory_created
        page_updated_count += inventory_updated

        permission_created_count = 0
        permission_updated_count = 0
        for permission_data in SYSTEM_PERMISSIONS:
            page_code = permission_data["page_code"]
            # 单独初始化库存时，跳过归属其他页面的权限。
            if inventory_only and page_code not in inventory_pages:
                continue
            _, created = Permission.objects.update_or_create(
                code=permission_data["code"],
                defaults={
                    "name": permission_data["name"],
                    "description": permission_data["description"],
                    "page": pages[page_code],
                    "is_system": True,
                    "is_active": True,
                },
            )
            permission_created_count += int(created)
            permission_updated_count += int(not created)

        self.stdout.write(
            self.style.SUCCESS(
                "RBAC初始化完成，"
                f"页面新增{page_created_count}项、"
                f"更新{page_updated_count}项，"
                f"权限新增{permission_created_count}项、"
                f"更新{permission_updated_count}项。"
            )
        )

    @staticmethod
    def _initialize_system_and_product_pages():
        page_created_count = 0
        page_updated_count = 0

        directory_defaults = {
            key: value
            for key, value in SYSTEM_DIRECTORY.items()
            if key != "code"
        }
        system_directory, directory_created = (
            Page.objects.update_or_create(
                code=SYSTEM_DIRECTORY["code"],
                defaults={
                    **directory_defaults,
                    "parent": None,
                },
            )
        )

        if directory_created:
            page_created_count += 1
        else:
            page_updated_count += 1

        pages = {}

        for page_data in SYSTEM_PAGES:
            page_defaults = {
                key: value
                for key, value in page_data.items()
                if key != "code"
            }
            page, created = Page.objects.update_or_create(
                code=page_data["code"],
                defaults={
                    **page_defaults,
                    "page_type": Page.Type.PAGE,
                    "parent": system_directory,
                    "is_visible": True,
                    "is_active": True,
                },
            )
            pages[page.code] = page

            if created:
                page_created_count += 1
            else:
                page_updated_count += 1

        product_directory_defaults = {
            key: value
            for key, value in PRODUCT_DIRECTORY.items()
            if key != "code"
        }
        product_directory, directory_created = (
            # 商品目录统一承载商品列表、分类标签和图片资源页面。
            Page.objects.update_or_create(
                code=PRODUCT_DIRECTORY["code"],
                defaults={
                    **product_directory_defaults,
                    "parent": None,
                },
            )
        )

        if directory_created:
            page_created_count += 1
        else:
            page_updated_count += 1

        _rename_legacy_product_pages()

        for page_data in PRODUCT_PAGES:
            page_defaults = {
                key: value
                for key, value in page_data.items()
                if key != "code"
            }
            page, created = Page.objects.update_or_create(
                code=page_data["code"],
                defaults={
                    **page_defaults,
                    "page_type": Page.Type.PAGE,
                    "parent": product_directory,
                    # 每个商品页面按自身前端交付状态决定菜单是否可见。
                    "is_visible": page_data.get(
                        "is_visible",
                        True,
                    ),
                    "is_active": True,
                },
            )
            pages[page.code] = page

            if created:
                page_created_count += 1
            else:
                page_updated_count += 1

        return pages, page_created_count, page_updated_count

    @staticmethod
    def _initialize_inventory_pages():
        inventory_directory, created = Page.objects.update_or_create(
            code=INVENTORY_DIRECTORY_CODE,
            defaults={
                "name": "库存管理",
                "page_type": Page.Type.DIRECTORY,
                "parent": None,
                "route_path": "/inventory",
                "component_key": None,
                "icon": "archive",
                "sort_order": 3,
                "is_visible": False,
                "is_active": True,
            },
        )
        pages = {}
        page_created_count = int(created)
        page_updated_count = int(not created)

        for page_data in INVENTORY_PAGES:
            code = page_data["code"]
            page, created = Page.objects.update_or_create(
                code=code,
                defaults={
                    **{key: value for key, value in page_data.items() if key != "code"},
                    "page_type": Page.Type.PAGE,
                    "parent": inventory_directory,
                    # 前端组件交付后再打开库存菜单。
                    "is_visible": False,
                    "is_active": True,
                },
            )
            pages[code] = page
            page_created_count += int(created)
            page_updated_count += int(not created)

        return pages, page_created_count, page_updated_count


def _rename_legacy_product_pages():
    """迁移旧商品页面编码并保留角色和权限关系。"""
    for legacy_code, current_code in LEGACY_PRODUCT_PAGE_CODES.items():
        legacy_page = Page.objects.filter(code=legacy_code).first()
        if legacy_page is None:
            continue

        current_page = Page.objects.filter(code=current_code).first()
        if current_page is None:
            legacy_page.code = current_code
            legacy_page.save(update_fields=["code", "updated_at"])
            continue

        role_ids = RolePage.objects.filter(
            page=legacy_page,
        ).values_list("role_id", flat=True)
        for role_id in role_ids:
            RolePage.objects.get_or_create(
                role_id=role_id,
                page=current_page,
            )

        Permission.objects.filter(page=legacy_page).update(
            page=current_page,
        )
        Page.objects.filter(parent=legacy_page).update(
            parent=current_page,
        )
        legacy_page.delete()
