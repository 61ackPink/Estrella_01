"""
-*- coding: utf-8 -*-
@File  : test_04_product_query_api.py
@Author: 61ackPink
@Time  : 2026/11/23
@Desc  : 商品主档列表和详情查询接口测试
"""

from decimal import Decimal

from django.test import TestCase
from rest_framework import status
from rest_framework.test import APIClient

from apps.assets.models import ImageAsset
from apps.audit.models import OperationLog
from apps.products.models import (
    Product,
    ProductCategory,
    ProductCategoryRelation,
    ProductImage,
    ProductSensitiveInfo,
    ProductTag,
    ProductTagRelation,
)
from apps.users.models import User


class ProductQueryAPITests(TestCase):
    """商品查询接口只返回普通信息并支持稳定筛选。"""

    def setUp(self):
        self.client = APIClient()
        self.root_user = _create_user("ProductQueryRoot", is_root=True)
        self.client.force_authenticate(self.root_user)

        self.category = ProductCategory.objects.create(
            name="家居",
            sort_order=10,
        )
        self.second_category = ProductCategory.objects.create(
            name="礼品",
            sort_order=20,
        )
        self.tag = ProductTag.objects.create(name="热销")
        self.second_tag = ProductTag.objects.create(name="新品")
        self.image = ImageAsset.objects.create(
            file="assets/images/2026/11/product-query.jpg",
            thumbnail=(
                "assets/thumbnails/2026/11/product-query.webp"
            ),
            original_filename="商品主图.jpg",
            image_format=ImageAsset.Format.JPEG,
            mime_type="image/jpeg",
            file_size=1024,
            width=800,
            height=800,
            uploaded_by=self.root_user,
        )
        self.product = Product.objects.create(
            sku="SKU-QUERY-001",
            name_zh="白色马克杯",
            name_en="White Mug",
            description_zh="不能出现在列表中的详情描述",
            description_en="Detail description",
            length_cm=Decimal("12.50"),
            width_cm=Decimal("10.00"),
            height_cm=Decimal("9.50"),
            weight_g=Decimal("350.00"),
            status=Product.Status.ACTIVE,
            created_by=self.root_user,
            updated_by=self.root_user,
        )
        ProductCategoryRelation.objects.create(
            product=self.product,
            category=self.category,
            sort_order=0,
        )
        ProductCategoryRelation.objects.create(
            product=self.product,
            category=self.second_category,
            sort_order=1,
        )
        ProductTagRelation.objects.create(
            product=self.product,
            tag=self.tag,
        )
        ProductImage.objects.create(
            product=self.product,
            image_asset=self.image,
            sort_order=0,
        )

        self.other_product = Product.objects.create(
            sku="SKU-QUERY-002",
            name_zh="黑色收纳盒",
            name_en="Black Box",
            status=Product.Status.DISABLED,
        )
        ProductCategoryRelation.objects.create(
            product=self.other_product,
            category=self.second_category,
            sort_order=0,
        )
        ProductTagRelation.objects.create(
            product=self.other_product,
            tag=self.second_tag,
        )

    def test_list_returns_paginated_public_summary(self):
        """列表返回主分类、主图和标签，不返回详情描述。"""
        response = self.client.get("/api/products/")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["count"], 2)
        result = next(
            item
            for item in response.data["results"]
            if item["id"] == self.product.pk
        )
        self.assertEqual(result["status_label"], "正常")
        self.assertEqual(result["primary_category"]["name"], "家居")
        self.assertTrue(result["primary_category"]["is_primary"])
        self.assertEqual(result["primary_image"]["id"], self.image.pk)
        self.assertTrue(result["primary_image"]["thumbnail_url"])
        self.assertTrue(result["primary_image"]["is_primary"])
        self.assertEqual(result["tags"][0]["name"], "热销")
        self.assertNotIn("description_zh", result)
        self.assertFalse(OperationLog.objects.exists())

    def test_list_supports_keyword_sku_status_category_and_tag_filters(self):
        """列表支持已经声明的五类查询条件。"""
        cases = [
            ("keyword=马克杯", self.product.pk),
            ("keyword=white", self.product.pk),
            ("sku=sku-query-001", self.product.pk),
            ("status=disabled", self.other_product.pk),
            (f"category_id={self.category.pk}", self.product.pk),
            (f"tag_id={self.second_tag.pk}", self.other_product.pk),
            (
                f"category_id={self.second_category.pk}"
                f"&tag_id={self.tag.pk}",
                self.product.pk,
            ),
        ]

        for query, expected_id in cases:
            with self.subTest(query=query):
                response = self.client.get(f"/api/products/?{query}")
                self.assertEqual(response.status_code, status.HTTP_200_OK)
                self.assertEqual(response.data["count"], 1)
                self.assertEqual(
                    response.data["results"][0]["id"],
                    expected_id,
                )

    def test_detail_returns_relations_and_ordinary_fields(self):
        """详情按顺序返回普通字段、关系和创建修改人。"""
        response = self.client.get(f"/api/products/{self.product.pk}/")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["sku"], "SKU-QUERY-001")
        self.assertEqual(response.data["length_cm"], "12.50")
        self.assertEqual(response.data["weight_g"], "350.00")
        self.assertEqual(
            [item["name"] for item in response.data["categories"]],
            ["家居", "礼品"],
        )
        self.assertEqual(response.data["images"][0]["id"], self.image.pk)
        self.assertEqual(
            response.data["primary_image"]["thumbnail_url"],
            response.data["images"][0]["thumbnail_url"],
        )
        self.assertEqual(
            response.data["created_by"]["username"],
            self.root_user.username,
        )
        self.assertEqual(response.data["updated_by"]["id"], self.root_user.pk)

    def test_detail_never_returns_sensitive_information(self):
        """普通详情不能通过关系字段泄露采购和价格资料。"""
        ProductSensitiveInfo.objects.create(
            product=self.product,
            purchase_cost=Decimal("99.9900"),
            purchase_currency="CNY",
            reference_price=Decimal("199.9900"),
            reference_currency="CNY",
            purchase_url="https://supplier.example.com/secret",
            contact_phone="13800000000",
            purchase_notes="保密采购备注",
        )

        response = self.client.get(f"/api/products/{self.product.pk}/")
        response_text = str(response.data)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertNotIn("sensitive_info", response.data)
        self.assertNotIn("purchase_cost", response.data)
        self.assertNotIn("99.9900", response_text)
        self.assertNotIn("13800000000", response_text)
        self.assertNotIn("保密采购备注", response_text)

    def test_invalid_filter_returns_400(self):
        """非法状态和非正数关系编号不能进入查询。"""
        invalid_status = self.client.get("/api/products/?status=unknown")
        invalid_category = self.client.get("/api/products/?category_id=0")

        self.assertEqual(
            invalid_status.status_code,
            status.HTTP_400_BAD_REQUEST,
        )
        self.assertEqual(
            invalid_category.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

    def test_missing_product_returns_404(self):
        """不存在的商品详情返回标准 404。"""
        response = self.client.get("/api/products/999999/")

        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_product_view_permission_is_required(self):
        """未登录或没有商品查看权限时不能读取主档。"""
        unauthenticated_client = APIClient()
        unauthorized_response = unauthenticated_client.get("/api/products/")

        ordinary_user = _create_user("NoProductQuery")
        self.client.force_authenticate(ordinary_user)
        forbidden_response = self.client.get("/api/products/")

        self.assertEqual(
            unauthorized_response.status_code,
            status.HTTP_401_UNAUTHORIZED,
        )
        self.assertEqual(
            forbidden_response.status_code,
            status.HTTP_403_FORBIDDEN,
        )


def _create_user(username, *, is_root=False):
    """创建商品查询接口测试用户。"""
    user = User(
        username=username,
        nickname=username,
        status=User.Status.ACTIVE,
        is_root=is_root,
    )
    user.set_password("SecurePassword123!")
    user.save()
    return user
