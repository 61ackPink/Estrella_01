"""
-*- coding: utf-8 -*-
@File  : init_rbac_permissions.py
@Author: 61ackPink
@Time  : 2026/11/05
@Desc  : 初始化RBAC系统权限
"""

from django.core.management.base import BaseCommand
from django.db import transaction

from apps.rbac.models import Permission


SYSTEM_PERMISSIONS = [
    {
        "name": "查看角色",
        "code": "roles.view",
        "description": "查看角色列表和角色详情。",
    },
    {
        "name": "创建角色",
        "code": "roles.create",
        "description": "创建新的角色。",
    },
    {
        "name": "修改角色",
        "code": "roles.update",
        "description": "修改角色信息和启用状态。",
    },
    {
        "name": "删除角色",
        "code": "roles.delete",
        "description": "删除没有被用户使用的角色。",
    },
    {
        "name": "配置角色授权",
        "code": "roles.authorize",
        "description": "查看和保存角色的页面及操作权限。",
    },
    {
        "name": "查看页面",
        "code": "pages.view",
        "description": "查看页面列表、详情和页面树。",
    },
    {
        "name": "创建页面",
        "code": "pages.create",
        "description": "创建目录或普通页面。",
    },
    {
        "name": "修改页面",
        "code": "pages.update",
        "description": "修改页面信息和层级关系。",
    },
    {
        "name": "删除页面",
        "code": "pages.delete",
        "description": "删除没有被使用的页面。",
    },
    {
        "name": "查看操作权限",
        "code": "permissions.view",
        "description": "查看操作权限列表和详情。",
    },
    {
        "name": "创建操作权限",
        "code": "permissions.create",
        "description": "创建新的操作权限。",
    },
    {
        "name": "修改操作权限",
        "code": "permissions.update",
        "description": "修改操作权限信息和启用状态。",
    },
    {
        "name": "删除操作权限",
        "code": "permissions.delete",
        "description": "删除没有分配给角色的操作权限。",
    },
    {
        "name": "查看用户",
        "code": "users.view",
        "description": "查看用户列表。",
    },
    {
        "name": "审核用户",
        "code": "users.review",
        "description": "审核用户的注册申请。",
    },
    {
        "name": "修改用户",
        "code": "users.update",
        "description": "修改用户的状态和角色。",
    },
    {
        "name": "删除用户",
        "code": "users.delete",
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

        for permission_data in SYSTEM_PERMISSIONS:
            _, created = Permission.objects.update_or_create(
                code=permission_data["code"],
                defaults={
                    "name": permission_data["name"],
                    "description": permission_data[
                        "description"
                    ],
                    "page": None,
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
