"""
-*- coding: utf-8 -*-
@File  : test_models.py
@Author: 61ackPink
@Time  : 2026/11/27
@Desc  : 服务商和国家站点的模型约束测试
"""

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models.deletion import ProtectedError
from django.test import TestCase

from apps.overseas_warehouse.models import InventoryProvider, InventorySite


class InventoryModelTests(TestCase):
    """验证基础配置能够保存且不会丢失站点归属。"""

    def setUp(self):
        self.provider = InventoryProvider.objects.create(
            code="provider_a",
            name="服务商 A",
        )

    def create_site(self, provider, code="th"):
        return InventorySite.objects.create(
            provider=provider,
            code=code,
            name="泰国站",
            country_code="TH",
        )

    def test_provider_code_is_unique(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            InventoryProvider.objects.create(code="provider_a", name="重复服务商")

    def test_site_code_is_unique_within_provider(self):
        self.create_site(self.provider)
        with self.assertRaises(IntegrityError), transaction.atomic():
            self.create_site(self.provider)

        other_provider = InventoryProvider.objects.create(
            code="provider_b",
            name="服务商 B",
        )
        self.assertEqual(self.create_site(other_provider).code, "th")

    def test_referenced_provider_is_protected(self):
        site = self.create_site(self.provider)
        with self.assertRaises(ProtectedError):
            self.provider.delete()
        site.refresh_from_db()
        self.assertEqual(site.provider_id, self.provider.pk)

    def test_provider_and_site_status_are_independent(self):
        site = self.create_site(self.provider)
        self.assertTrue(self.provider.is_active)
        self.provider.is_active = False
        self.provider.save(update_fields=["is_active", "updated_at"])
        site.refresh_from_db()
        self.assertTrue(site.is_active)

    def test_invalid_codes_fail_model_validation(self):
        provider = InventoryProvider(code="Invalid-Code", name="服务商")
        with self.assertRaises(ValidationError) as provider_error:
            provider.full_clean()
        self.assertIn("code", provider_error.exception.message_dict)

        site = InventorySite(
            provider=self.provider,
            code="Invalid-Code",
            name="站点",
            country_code="th",
        )
        with self.assertRaises(ValidationError) as site_error:
            site.full_clean()
        self.assertEqual(set(site_error.exception.message_dict), {"code", "country_code"})
