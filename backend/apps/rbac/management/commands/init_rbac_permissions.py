"""
-*- coding: utf-8 -*-
@File  : init_rbac_permissions.py
@Author: 61ackPink
@Time  : 2026/11/22
@Desc  : 初始化RBAC系统权限
"""

from django.core.management.base import BaseCommand
from django.db import transaction

from apps.rbac.config.initial_permissions import (
    INITIAL_PERMISSIONS,
    iter_initial_permissions,
)
from apps.rbac.models import Page, Permission


class Command(BaseCommand):
    """初始化RBAC系统页面和操作权限。"""

    help = "创建或更新RBAC系统页面和操作权限。"

    @transaction.atomic
    def handle(self, *args, **options):
        """先登记页面，再登记依赖这些页面的操作权限。"""
        pages, page_created_count, page_updated_count = _initialize_pages()
        permission_created_count, permission_updated_count = _initialize_permissions(pages)

        self.stdout.write(
            self.style.SUCCESS(
                "RBAC初始化完成，"
                f"页面新增{page_created_count}项、"
                f"更新{page_updated_count}项，"
                f"权限新增{permission_created_count}项、"
                f"更新{permission_updated_count}项。"
            )
        )


def _initialize_pages():
    """按业务分组登记页面和父子关系，返回页面索引与数量。"""
    pages = {}
    created_count = 0
    updated_count = 0

    for config in INITIAL_PERMISSIONS.values():
        preserve_visibility = config.get("preserve_menu_visibility", False)

        for code, page_config in config.get("pages", {}).items():
            defaults = dict(page_config)
            parent_code = defaults.pop("parent_code")
            visibility = defaults.pop("is_visible", True)
            defaults.pop("permissions", None)
            defaults["parent"] = pages[parent_code] if parent_code is not None else None
            defaults.setdefault("page_type", Page.Type.PAGE)
            defaults.setdefault("is_active", True)

            # 启用保留规则时，菜单可见性只在首次创建时写入。
            create_defaults = {**defaults, "is_visible": visibility}
            if not preserve_visibility:
                defaults = create_defaults

            page, created = Page.objects.update_or_create(
                code=code,
                defaults=defaults,
                create_defaults=create_defaults,
            )
            pages[code] = page

            if created:
                created_count += 1
            else:
                updated_count += 1

    return pages, created_count, updated_count


def _initialize_permissions(pages):
    """按权限在配置中的位置，关联所属页面或登记为独立权限。"""
    created_count = 0
    updated_count = 0

    for page_code, code, permission_config in iter_initial_permissions():
        page = pages[page_code] if page_code is not None else None
        _, created = Permission.objects.update_or_create(
            code=code,
            defaults={
                "name": permission_config["name"],
                "description": permission_config["description"],
                "page": page,
                "is_system": True,
                "is_active": True,
            },
        )

        if created:
            created_count += 1
        else:
            updated_count += 1

    return created_count, updated_count
