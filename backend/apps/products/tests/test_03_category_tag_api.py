"""
-*- coding: utf-8 -*-
@File  : test_03_category_tag_api.py
@Author: 61ackPink
@Time  : 2026/11/22
@Desc  : 商品分类和标签 API 测试
"""

from django.test import TestCase
from rest_framework import status
from rest_framework.test import APIClient

from apps.audit.models import OperationLog
from apps.products.models import (
    Product,
    ProductCategory,
    ProductCategoryRelation,
    ProductTag,
    ProductTagRelation,
)
from apps.products.models.category import UNCATEGORIZED_CATEGORY_CODE
from apps.rbac.models import Page, Permission, Role
from apps.users.models import User


class ProductCategoryTagAPITests(TestCase):
    """分类和标签接口遵守分页、权限和删除规则。"""

    def setUp(self):
        self.client = APIClient()
        self.root_user = _create_user("ProductRoot", is_root=True)
        self.client.force_authenticate(self.root_user)

    def test_category_list_returns_paginated_system_category(self):
        """分类列表使用公共分页结构并包含系统未分类。"""
        response = self.client.get("/api/products/categories/")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["count"], 1)
        result = response.data["results"][0]
        self.assertEqual(result["code"], UNCATEGORIZED_CATEGORY_CODE)
        self.assertTrue(result["is_system"])

    def test_category_create_update_and_delete(self):
        """分类完整写入流程返回稳定响应。"""
        create_response = self.client.post(
            "/api/products/categories/",
            {
                "name": "礼盒",
                "description": "礼盒商品",
                "sort_order": 10,
            },
            format="json",
        )
        self.assertEqual(
            create_response.status_code,
            status.HTTP_201_CREATED,
        )
        category_id = create_response.data["id"]

        update_response = self.client.patch(
            f"/api/products/categories/{category_id}/",
            {"name": "精品礼盒"},
            format="json",
        )
        self.assertEqual(update_response.status_code, status.HTTP_200_OK)
        self.assertEqual(update_response.data["name"], "精品礼盒")

        delete_response = self.client.delete(
            f"/api/products/categories/{category_id}/",
        )
        self.assertEqual(delete_response.status_code, status.HTTP_200_OK)
        self.assertEqual(delete_response.data["affected_product_count"], 0)

    def test_deleting_category_promotes_next_category(self):
        """接口删除主分类后返回影响数量并递补第二分类。"""
        product = Product.objects.create(name_zh="测试商品")
        first = ProductCategory.objects.create(name="第一分类")
        second = ProductCategory.objects.create(name="第二分类")
        ProductCategoryRelation.objects.create(
            product=product,
            category=first,
            sort_order=0,
        )
        ProductCategoryRelation.objects.create(
            product=product,
            category=second,
            sort_order=1,
        )

        response = self.client.delete(
            f"/api/products/categories/{first.pk}/",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["affected_product_count"], 1)
        relation = product.category_relations.get()
        self.assertEqual(relation.category, second)
        self.assertEqual(relation.sort_order, 0)

    def test_system_category_delete_returns_business_error_and_log(self):
        """系统未分类删除失败并保留可追溯日志。"""
        category = ProductCategory.objects.get(
            code=UNCATEGORIZED_CATEGORY_CODE,
        )

        response = self.client.delete(
            f"/api/products/categories/{category.pk}/",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(
            response.data["code"],
            "system_category_delete_protected",
        )
        self.assertTrue(
            OperationLog.objects.filter(
                action="product_categories.delete",
                result=OperationLog.Result.FAILED,
            ).exists()
        )
        log = OperationLog.objects.get(
            action="product_categories.delete",
            result=OperationLog.Result.FAILED,
        )
        self.assertEqual(log.summary, "删除商品分类【未分类】")
        self.assertEqual(log.failure_message, "系统分类不能删除。")

    def test_tag_create_list_update_and_delete(self):
        """标签接口支持完整 CRUD，删除不影响商品。"""
        create_response = self.client.post(
            "/api/products/tags/",
            {"name": "新品"},
            format="json",
        )
        self.assertEqual(
            create_response.status_code,
            status.HTTP_201_CREATED,
        )
        tag_id = create_response.data["id"]
        product = Product.objects.create(name_zh="测试商品")
        ProductTagRelation.objects.create(
            product=product,
            tag_id=tag_id,
        )

        list_response = self.client.get(
            "/api/products/tags/?keyword=新品",
        )
        self.assertEqual(list_response.data["results"][0]["product_count"], 1)

        update_response = self.client.patch(
            f"/api/products/tags/{tag_id}/",
            {"description": "本月新品"},
            format="json",
        )
        self.assertEqual(update_response.status_code, status.HTTP_200_OK)

        delete_response = self.client.delete(
            f"/api/products/tags/{tag_id}/",
        )
        self.assertEqual(delete_response.status_code, status.HTTP_200_OK)
        self.assertEqual(delete_response.data["affected_product_count"], 1)
        self.assertTrue(Product.objects.filter(pk=product.pk).exists())
        self.assertFalse(ProductTag.objects.filter(pk=tag_id).exists())

    def test_manage_without_permission_returns_403_and_audit_log(self):
        """高风险分类写入权限拒绝需要进入操作日志。"""
        ordinary_user = _create_user("NoProductPermission")
        self.client.force_authenticate(ordinary_user)

        response = self.client.post(
            "/api/products/categories/",
            {"name": "无权分类"},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        log = OperationLog.objects.get(
            action="products.manage_taxonomy",
            result=OperationLog.Result.FAILED,
        )
        self.assertEqual(log.target_type, "product_category")
        self.assertEqual(log.failure_code, "rbac_permission_denied")

    def test_tag_manage_denial_uses_tag_audit_target(self):
        """同一管理权限在标签接口拒绝时使用标签目标。"""
        ordinary_user = _create_user("NoTagPermission")
        self.client.force_authenticate(ordinary_user)

        response = self.client.post(
            "/api/products/tags/",
            {"name": "无权标签"},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        log = OperationLog.objects.get(
            action="products.manage_taxonomy",
            result=OperationLog.Result.FAILED,
        )
        self.assertEqual(log.target_type, "product_tag")
        self.assertEqual(log.failure_code, "rbac_permission_denied")

    def test_taxonomy_view_permission_reads_category_and_tag_lists(self):
        """分类标签专用查看权限可以独立读取两个列表。"""
        ordinary_user = _create_user("NoProductView")
        self.client.force_authenticate(ordinary_user)

        response = self.client.get("/api/products/categories/")

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

        role = Role.objects.create(
            name="分类标签查看角色",
            code="taxonomy_view_role",
        )
        taxonomy_page = Page.objects.create(
            name="分类与标签",
            code="products_taxonomy",
            component_key="product-taxonomy-management",
        )
        permission = Permission.objects.create(
            name="查看商品分类和标签",
            code="products_taxonomy.view",
            page=taxonomy_page,
        )
        role.permissions.add(permission)
        ordinary_user.role = role
        ordinary_user.save(update_fields=["role"])

        category_response = self.client.get("/api/products/categories/")
        tag_response = self.client.get("/api/products/tags/")

        self.assertEqual(category_response.status_code, status.HTTP_200_OK)
        self.assertEqual(tag_response.status_code, status.HTTP_200_OK)


def _create_user(username, *, is_root=False):
    """创建分类标签接口测试用户。"""
    user = User(
        username=username,
        nickname=username,
        status=User.Status.ACTIVE,
        is_root=is_root,
    )
    user.set_password("SecurePassword123!")
    user.save()
    return user
