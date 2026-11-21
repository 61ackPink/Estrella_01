"""
-*- coding: utf-8 -*-
@File  : test_09_product_sensitive_api.py
@Author: 61ackPink
@Time  : 2026/11/21
@Desc  : 商品敏感资料权限、校验和日志脱敏测试
"""

import json
from decimal import Decimal
from unittest.mock import patch

from django.test import TestCase
from rest_framework import status
from rest_framework.test import APIClient

from apps.audit.models import OperationLog
from apps.audit.services import build_operation_log_presentation
from apps.products.models import Product, ProductSensitiveInfo
from apps.products.services import update_product_sensitive_info
from apps.rbac.models import Permission, Role
from apps.users.models import User


class ProductSensitiveInfoAPITests(TestCase):
    """敏感资料接口隔离普通详情并分别执行查看和修改权限。"""

    def setUp(self):
        self.client = APIClient()
        self.root_user = _create_user("SensitiveRoot", is_root=True)
        self.client.force_authenticate(self.root_user)
        self.product = Product.objects.create(
            sku="SKU-SENSITIVE",
            name_zh="敏感资料商品",
            status=Product.Status.DRAFT,
            created_by=self.root_user,
            updated_by=self.root_user,
        )
        self.url = f"/api/products/{self.product.pk}/sensitive-info/"

    def test_get_without_record_returns_stable_empty_values_without_writing(self):
        """首次读取返回空结构，不自动创建敏感资料记录。"""
        response = self.client.get(self.url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["product_id"], self.product.pk)
        self.assertIsNone(response.data["purchase_cost"])
        self.assertEqual(response.data["purchase_currency"], "")
        self.assertIsNone(response.data["reference_price"])
        self.assertEqual(response.data["reference_currency"], "")
        self.assertEqual(response.data["purchase_url"], "")
        self.assertEqual(response.data["contact_phone"], "")
        self.assertEqual(response.data["purchase_notes"], "")
        self.assertIsNone(response.data["created_at"])
        self.assertIsNone(response.data["updated_at"])
        self.assertFalse(ProductSensitiveInfo.objects.exists())

    def test_get_returns_existing_sensitive_information(self):
        """拥有查看权限时返回现有采购和价格资料。"""
        ProductSensitiveInfo.objects.create(
            product=self.product,
            purchase_cost=Decimal("12.5000"),
            purchase_currency="CNY",
            reference_price=Decimal("25.0000"),
            reference_currency="USD",
            purchase_url="https://example.com/purchase",
            contact_phone="13800000000",
            purchase_notes="内部采购备注",
        )

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["purchase_cost"], "12.5000")
        self.assertEqual(response.data["purchase_currency"], "CNY")
        self.assertEqual(response.data["reference_price"], "25.0000")
        self.assertEqual(response.data["reference_currency"], "USD")
        self.assertEqual(
            response.data["purchase_url"],
            "https://example.com/purchase",
        )

    def test_patch_creates_record_normalizes_currency_and_redacts_log(self):
        """首次修改创建记录，日志只保存变化字段编码。"""
        operator = _create_user("SensitiveEditor", is_root=True)
        self.client.force_authenticate(operator)
        payload = {
            "purchase_cost": "12.5000",
            "purchase_currency": "cny",
            "reference_price": "25.0000",
            "reference_currency": "usd",
            "purchase_url": "https://secret.example.com/item",
            "contact_phone": "13800000000",
            "purchase_notes": "仅内部可见的采购备注",
        }

        response = self.client.patch(self.url, payload, format="json")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["purchase_currency"], "CNY")
        self.assertEqual(response.data["reference_currency"], "USD")
        sensitive_info = ProductSensitiveInfo.objects.get(
            product=self.product,
        )
        self.assertEqual(sensitive_info.purchase_cost, Decimal("12.5000"))
        self.product.refresh_from_db()
        self.assertEqual(self.product.updated_by, operator)
        log = OperationLog.objects.get(
            action="product_sensitive_info.update",
        )
        self.assertEqual(
            log.changes["changed_sensitive_fields"],
            list(payload),
        )
        self.assertEqual(
            log.summary,
            "修改了商品敏感资料【SKU-SENSITIVE】",
        )
        presentation = build_operation_log_presentation(log)
        self.assertEqual(
            presentation["changes"][0]["label"],
            "已修改的敏感字段",
        )
        serialized_log = json.dumps(
            {
                "summary": log.summary,
                "changes": log.changes,
                "failure_message": log.failure_message,
            },
            ensure_ascii=False,
        )
        for sensitive_value in payload.values():
            self.assertNotIn(str(sensitive_value), serialized_log)

    def test_partial_update_uses_existing_pair_value(self):
        """局部修改金额时可以沿用已经存在的币种。"""
        ProductSensitiveInfo.objects.create(
            product=self.product,
            purchase_cost=Decimal("10.0000"),
            purchase_currency="CNY",
        )

        response = self.client.patch(
            self.url,
            {"purchase_cost": "18.8000"},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["purchase_cost"], "18.8000")
        self.assertEqual(response.data["purchase_currency"], "CNY")

    def test_amount_and_currency_can_be_cleared_explicitly_together(self):
        """金额和币种同时提交空值时完整清除这一组资料。"""
        ProductSensitiveInfo.objects.create(
            product=self.product,
            purchase_cost=Decimal("10.0000"),
            purchase_currency="CNY",
        )

        response = self.client.patch(
            self.url,
            {"purchase_cost": None, "purchase_currency": ""},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIsNone(response.data["purchase_cost"])
        self.assertEqual(response.data["purchase_currency"], "")

    def test_amount_and_currency_must_be_filled_or_cleared_together(self):
        """只清空金额或币种会被拒绝并保留原资料。"""
        sensitive_info = ProductSensitiveInfo.objects.create(
            product=self.product,
            purchase_cost=Decimal("10.0000"),
            purchase_currency="CNY",
            reference_price=Decimal("20.0000"),
            reference_currency="USD",
        )
        cases = [
            ({"purchase_cost": None}, "purchase_currency"),
            ({"purchase_currency": ""}, "purchase_currency"),
            ({"reference_price": None}, "reference_currency"),
            ({"reference_currency": ""}, "reference_currency"),
        ]

        for payload, expected_field in cases:
            with self.subTest(payload=payload):
                response = self.client.patch(
                    self.url,
                    payload,
                    format="json",
                )
                self.assertEqual(
                    response.status_code,
                    status.HTTP_400_BAD_REQUEST,
                )
                self.assertIn(expected_field, response.data)

        sensitive_info.refresh_from_db()
        self.assertEqual(sensitive_info.purchase_cost, Decimal("10.0000"))
        self.assertEqual(sensitive_info.purchase_currency, "CNY")
        self.assertFalse(OperationLog.objects.exists())

    def test_patch_rejects_invalid_values_empty_and_unknown_fields(self):
        """金额、币种、链接、空请求和额外字段执行明确校验。"""
        cases = [
            ({"purchase_cost": "0"}, "purchase_cost"),
            (
                {"purchase_cost": "1", "purchase_currency": "CN1"},
                "purchase_currency",
            ),
            (
                {"purchase_cost": "1", "purchase_currency": "人民币"},
                "purchase_currency",
            ),
            ({"purchase_url": "not-a-url"}, "purchase_url"),
            ({}, "non_field_errors"),
            ({"supplier_name": "不支持"}, "supplier_name"),
        ]

        for payload, expected_field in cases:
            with self.subTest(payload=payload):
                response = self.client.patch(
                    self.url,
                    payload,
                    format="json",
                )
                self.assertEqual(
                    response.status_code,
                    status.HTTP_400_BAD_REQUEST,
                )
                self.assertIn(expected_field, response.data)

        self.assertFalse(ProductSensitiveInfo.objects.exists())

    def test_unchanged_payload_does_not_write_record_or_log(self):
        """归一化后没有变化时返回稳定业务错误。"""
        response = self.client.patch(
            self.url,
            {"contact_phone": ""},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(
            response.data["code"],
            "product_sensitive_not_changed",
        )
        self.assertFalse(ProductSensitiveInfo.objects.exists())
        self.assertFalse(OperationLog.objects.exists())

    def test_all_product_statuses_can_update_sensitive_information(self):
        """敏感资料维护不参与商品生命周期完整性判断。"""
        for product_status in Product.Status.values:
            product = Product.objects.create(
                sku=f"SKU-{product_status}",
                status=product_status,
            )
            response = self.client.patch(
                f"/api/products/{product.pk}/sensitive-info/",
                {"contact_phone": f"phone-{product_status}"},
                format="json",
            )

            with self.subTest(product_status=product_status):
                self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_normal_product_detail_never_exposes_sensitive_fields(self):
        """普通商品详情即使已有资料也不返回任何敏感字段。"""
        ProductSensitiveInfo.objects.create(
            product=self.product,
            purchase_cost=Decimal("99.0000"),
            purchase_currency="CNY",
            contact_phone="13800000000",
        )

        response = self.client.get(f"/api/products/{self.product.pk}/")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        for field in {
            "purchase_cost",
            "purchase_currency",
            "reference_price",
            "reference_currency",
            "purchase_url",
            "contact_phone",
            "purchase_notes",
            "sensitive_info",
        }:
            self.assertNotIn(field, response.data)

    def test_view_and_update_permissions_are_separate(self):
        """查看权限允许只读，修改权限允许写入并返回修改结果。"""
        view_permission = Permission.objects.create(
            name="查看商品敏感资料",
            code="products.view_sensitive",
        )
        update_permission = Permission.objects.create(
            name="修改商品敏感资料",
            code="products.update_sensitive",
        )
        viewer = _create_user_with_permission(
            "SensitiveViewer",
            "sensitive_viewer",
            view_permission,
        )
        editor = _create_user_with_permission(
            "SensitiveWriter",
            "sensitive_writer",
            update_permission,
        )

        self.client.force_authenticate(viewer)
        view_response = self.client.get(self.url)
        denied_patch = self.client.patch(
            self.url,
            {"contact_phone": "viewer-cannot-write"},
            format="json",
        )

        self.client.force_authenticate(editor)
        patch_response = self.client.patch(
            self.url,
            {"contact_phone": "editor-can-write"},
            format="json",
        )
        denied_get = self.client.get(self.url)

        self.assertEqual(view_response.status_code, status.HTTP_200_OK)
        self.assertEqual(denied_patch.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(patch_response.status_code, status.HTTP_200_OK)
        self.assertEqual(
            patch_response.data["contact_phone"],
            "editor-can-write",
        )
        self.assertEqual(denied_get.status_code, status.HTTP_403_FORBIDDEN)
        denial_log = OperationLog.objects.get(
            action="products.update_sensitive",
            result=OperationLog.Result.FAILED,
        )
        self.assertEqual(denial_log.target_type, "product")
        self.assertEqual(denial_log.target_id, str(self.product.pk))
        self.assertEqual(denial_log.failure_code, "rbac_permission_denied")

    def test_missing_product_returns_404(self):
        """不存在的商品不能读取或修改敏感资料。"""
        get_response = self.client.get(
            "/api/products/999999/sensitive-info/",
        )
        patch_response = self.client.patch(
            "/api/products/999999/sensitive-info/",
            {"contact_phone": "none"},
            format="json",
        )

        self.assertEqual(get_response.status_code, status.HTTP_404_NOT_FOUND)
        self.assertEqual(patch_response.status_code, status.HTTP_404_NOT_FOUND)


class ProductSensitiveInfoServiceTests(TestCase):
    """敏感资料、商品修改人和脱敏日志保持同事务提交。"""

    def setUp(self):
        self.operator = _create_user("SensitiveService", is_root=True)
        self.product = Product.objects.create(
            sku="SKU-SENSITIVE-ROLLBACK",
            updated_by=None,
        )

    @patch(
        "apps.products.services.product_sensitive_service.create_operation_log",
        side_effect=RuntimeError("audit failed"),
    )
    def test_audit_failure_rolls_back_sensitive_info_and_operator(
        self,
        _mock_log,
    ):
        """日志失败时敏感资料和商品修改人一起回滚。"""
        with self.assertRaisesMessage(RuntimeError, "audit failed"):
            update_product_sensitive_info(
                product_id=self.product.pk,
                operator=self.operator,
                purchase_cost=Decimal("10.0000"),
                purchase_currency="CNY",
            )

        self.assertFalse(ProductSensitiveInfo.objects.exists())
        self.product.refresh_from_db()
        self.assertIsNone(self.product.updated_by)
        self.assertFalse(OperationLog.objects.exists())


def _create_user(username, *, is_root=False, role=None):
    """创建商品敏感资料接口测试用户。"""
    user = User(
        username=username,
        nickname=username,
        status=User.Status.ACTIVE,
        is_root=is_root,
        role=role,
    )
    user.set_password("SecurePassword123!")
    user.save()
    return user


def _create_user_with_permission(username, role_code, permission):
    """创建只拥有指定敏感资料权限的普通用户。"""
    role = Role.objects.create(
        name=username,
        code=role_code,
        is_active=True,
    )
    role.permissions.add(permission)
    return _create_user(username, role=role)
