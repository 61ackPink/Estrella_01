"""
-*- coding: utf-8 -*-
@File  : test_11_product_sku_suggestion_api.py
@Author: 61ackPink
@Time  : 2026/11/21
@Desc  : 商品 SKU 编号推荐接口测试
"""

from django.test import TestCase
from rest_framework import status
from rest_framework.test import APIClient

from apps.audit.models import OperationLog
from apps.products.models import Product
from apps.users.models import User


class ProductSkuSuggestionAPITests(TestCase):
    """SKU 推荐只读取仍存在商品，不预占或修改编号。"""

    def setUp(self):
        self.client = APIClient()
        self.root_user = _create_user("SkuSuggestionRoot", is_root=True)
        self.client.force_authenticate(self.root_user)

    def test_returns_first_number_when_prefix_has_no_existing_sku(self):
        """没有匹配编号时从三位数 001 开始。"""
        response = self.client.get(
            "/api/products/sku-suggestion/?prefix=SET",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["prefix"], "SET")
        self.assertEqual(response.data["suggested_sku"], "SET-001")
        self.assertFalse(Product.objects.exists())
        self.assertFalse(OperationLog.objects.exists())

    def test_uses_numeric_maximum_and_ignores_nonstandard_skus(self):
        """匹配不区分大小写，并忽略非纯数字后缀。"""
        for sku in {
            "set-002",
            "SET-010",
            "SET-A11",
            "SET-011-X",
            "OTHER-999",
        }:
            Product.objects.create(sku=sku)

        response = self.client.get(
            "/api/products/sku-suggestion/?prefix=SeT",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["prefix"], "SeT")
        self.assertEqual(response.data["suggested_sku"], "SeT-011")

    def test_keeps_existing_number_width_and_expands_when_needed(self):
        """历史编号宽度至少三位，进位时可以自然扩展。"""
        Product.objects.create(sku="BOX-0001")
        first_response = self.client.get(
            "/api/products/sku-suggestion/?prefix=BOX",
        )
        self.assertEqual(
            first_response.data["suggested_sku"],
            "BOX-0002",
        )

        Product.objects.create(sku="CASE-0999")
        expanded_response = self.client.get(
            "/api/products/sku-suggestion/?prefix=CASE",
        )
        self.assertEqual(
            expanded_response.data["suggested_sku"],
            "CASE-1000",
        )

    def test_supports_internal_hyphen_and_underscore_in_prefix(self):
        """复合前缀按完整文本匹配，不与较短前缀混淆。"""
        Product.objects.create(sku="HOME_SET-A-001")
        Product.objects.create(sku="HOME_SET-999")

        response = self.client.get(
            "/api/products/sku-suggestion/?prefix=HOME_SET-A",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(
            response.data["suggested_sku"],
            "HOME_SET-A-002",
        )

    def test_repeated_queries_do_not_reserve_sku(self):
        """推荐值只有商品实际保存后才会递增。"""
        first_response = self.client.get(
            "/api/products/sku-suggestion/?prefix=NEW",
        )
        second_response = self.client.get(
            "/api/products/sku-suggestion/?prefix=NEW",
        )
        self.assertEqual(
            first_response.data["suggested_sku"],
            second_response.data["suggested_sku"],
        )

        Product.objects.create(sku=first_response.data["suggested_sku"])
        third_response = self.client.get(
            "/api/products/sku-suggestion/?prefix=NEW",
        )
        self.assertEqual(third_response.data["suggested_sku"], "NEW-002")

    def test_invalid_prefix_returns_400(self):
        """缺失、空白和非标准前缀不能进入推荐查询。"""
        invalid_queries = [
            "",
            "?prefix=",
            "?prefix=SET-",
            "?prefix=SET%20A",
            "?prefix=%E5%95%86%E5%93%81",
            f"?prefix={'A' * 91}",
        ]

        for query in invalid_queries:
            with self.subTest(query=query):
                response = self.client.get(
                    f"/api/products/sku-suggestion/{query}",
                )
                self.assertEqual(
                    response.status_code,
                    status.HTTP_400_BAD_REQUEST,
                )

    def test_exhausted_prefix_returns_stable_business_error(self):
        """下一个编号超过 SKU 长度时提示更换前缀。"""
        prefix = "A" * 90
        Product.objects.create(sku=f"{prefix}-999999999")

        response = self.client.get(
            f"/api/products/sku-suggestion/?prefix={prefix}",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(
            response.data["code"],
            "product_sku_suggestion_exhausted",
        )

    def test_requires_login_and_product_create_permission(self):
        """SKU 推荐属于商品创建辅助能力。"""
        unauthenticated_client = APIClient()
        unauthorized_response = unauthenticated_client.get(
            "/api/products/sku-suggestion/?prefix=SET",
        )

        ordinary_user = _create_user("NoSkuSuggestion")
        self.client.force_authenticate(ordinary_user)
        forbidden_response = self.client.get(
            "/api/products/sku-suggestion/?prefix=SET",
        )

        self.assertEqual(
            unauthorized_response.status_code,
            status.HTTP_401_UNAUTHORIZED,
        )
        self.assertEqual(
            forbidden_response.status_code,
            status.HTTP_403_FORBIDDEN,
        )
        self.assertFalse(OperationLog.objects.exists())


def _create_user(username, *, is_root=False):
    """创建商品 SKU 推荐接口测试用户。"""
    user = User(
        username=username,
        nickname=username,
        status=User.Status.ACTIVE,
        is_root=is_root,
    )
    user.set_password("SecurePassword123!")
    user.save()
    return user
