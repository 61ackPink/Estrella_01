"""
-*- coding: utf-8 -*-
@File  : init_rbac_permissions.py
@Author: 61ackPink
@Time  : 2026/11/05
@Desc  : 初始化RBAC系统权限
"""

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from apps.rbac.models import Page, Permission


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
]


class Command(BaseCommand):
    """初始化RBAC系统权限。"""

    help = "创建或更新RBAC管理接口需要的系统权限。"

    @transaction.atomic
    def handle(self, *args, **options):
        """创建或更新系统权限。"""
        created_count = 0
        updated_count = 0

        page_codes = {
            permission_data["page_code"]
            for permission_data in SYSTEM_PERMISSIONS
        }
        pages = {
            page.code: page
            for page in Page.objects.filter(
                code__in=page_codes,
            )
        }

        missing_page_codes = page_codes - pages.keys()

        if missing_page_codes:
            missing_codes = "、".join(
                sorted(missing_page_codes)
            )
            raise CommandError(
                f"找不到页面：{missing_codes}。请先创建这些页面。"
            )

        directory_page_codes = {
            code
            for code, page in pages.items()
            if page.page_type != Page.Type.PAGE
        }

        if directory_page_codes:
            directory_codes = "、".join(
                sorted(directory_page_codes)
            )
            raise CommandError(
                f"这些编码对应的不是普通页面：{directory_codes}。"
            )

        for permission_data in SYSTEM_PERMISSIONS:
            page = pages[permission_data["page_code"]]

            _, created = Permission.objects.update_or_create(
                code=permission_data["code"],
                defaults={
                    "name": permission_data["name"],
                    "description": permission_data[
                        "description"
                    ],
                    "page": page,
                    "is_system": True,
                    "is_active": True,
                },
            )

            if created:
                created_count += 1
            else:
                updated_count += 1

        self.stdout.write(
            self.style.SUCCESS(
                "RBAC系统权限初始化完成，"
                f"新增{created_count}项，"
                f"更新{updated_count}项。"
            )
        )
