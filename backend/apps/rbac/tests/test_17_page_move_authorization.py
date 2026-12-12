"""
-*- coding: utf-8 -*-
@File  : test_17_page_move_authorization.py
@Author: 61ackPink
@Time  : 2026/12/12
@Desc  : 页面移动后的角色目录授权测试
"""

from django.test import TestCase

from apps.rbac.models import Page, Role
from apps.rbac.services import delete_page, update_page
from apps.users.models import User


class PageMoveAuthorizationTests(TestCase):
    """页面移动后应同步角色依赖的目录授权。"""

    def setUp(self):
        """创建操作人、角色和两个目录。"""
        self.operator = User.objects.create(
            username="PageMoveRoot",
            nickname="页面移动根管理员",
            status=User.Status.ACTIVE,
            is_root=True,
        )
        self.role = Role.objects.create(
            name="页面移动测试角色",
            code="page_move_test_role",
        )
        self.directory_a = Page.objects.create(
            name="目录A",
            code="move_directory_a",
            page_type=Page.Type.DIRECTORY,
        )
        self.directory_b = Page.objects.create(
            name="目录B",
            code="move_directory_b",
            page_type=Page.Type.DIRECTORY,
        )

    def test_move_page_replaces_role_directory_authorization(self):
        """移动页面后应移除旧目录并补上新目录。"""
        page = Page.objects.create(
            name="页面A",
            code="move_page_a",
            parent=self.directory_a,
            component_key="move-page-a",
        )
        self.role.pages.set([self.directory_a, page])

        update_page(
            page_id=page.pk,
            parent_id=self.directory_b.pk,
            operator=self.operator,
        )

        role_page_ids = set(
            self.role.pages.values_list("id", flat=True)
        )
        self.assertEqual(
            role_page_ids,
            {self.directory_b.pk, page.pk},
        )

        delete_page(
            page_id=self.directory_a.pk,
            operator=self.operator,
        )
        self.assertFalse(
            Page.objects.filter(pk=self.directory_a.pk).exists()
        )

    def test_move_page_keeps_old_directory_used_by_other_page(self):
        """旧目录还有已授权页面时不能移除旧目录授权。"""
        moved_page = Page.objects.create(
            name="待移动页面",
            code="move_target_page",
            parent=self.directory_a,
            component_key="move-target-page",
        )
        remaining_page = Page.objects.create(
            name="保留页面",
            code="move_remaining_page",
            parent=self.directory_a,
            component_key="move-remaining-page",
        )
        self.role.pages.set([
            self.directory_a,
            moved_page,
            remaining_page,
        ])

        update_page(
            page_id=moved_page.pk,
            parent_id=self.directory_b.pk,
            operator=self.operator,
        )

        role_page_ids = set(
            self.role.pages.values_list("id", flat=True)
        )
        self.assertEqual(
            role_page_ids,
            {
                self.directory_a.pk,
                self.directory_b.pk,
                moved_page.pk,
                remaining_page.pk,
            },
        )

    def test_move_directory_syncs_roles_of_descendant_pages(self):
        """移动目录时应同步其下级页面所属角色的上级目录。"""
        child_directory = Page.objects.create(
            name="子目录",
            code="move_child_directory",
            page_type=Page.Type.DIRECTORY,
            parent=self.directory_a,
        )
        page = Page.objects.create(
            name="子页面",
            code="move_child_page",
            parent=child_directory,
            component_key="move-child-page",
        )
        self.role.pages.set([
            self.directory_a,
            child_directory,
            page,
        ])

        update_page(
            page_id=child_directory.pk,
            parent_id=self.directory_b.pk,
            operator=self.operator,
        )

        role_page_ids = set(
            self.role.pages.values_list("id", flat=True)
        )
        self.assertEqual(
            role_page_ids,
            {self.directory_b.pk, child_directory.pk, page.pk},
        )
