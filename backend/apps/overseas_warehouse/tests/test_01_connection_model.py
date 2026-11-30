"""
-*- coding: utf-8 -*-
@File  : test_01_connection_model.py
@Author: 61ackPink
@Time  : 2026/11/30
@Desc  : 验证海外仓连接模型和数据库约束
"""

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.utils import timezone

from apps.overseas_warehouse.models import OverseasWarehouseConnection


class OverseasWarehouseConnectionTests(TestCase):
    def connection_data(self, **overrides):
        return {
            "provider_code": OverseasWarehouseConnection.Provider.YUANCANG,
            "name": "主账号",
            "credential_ciphertext": "fake-ciphertext-for-model-test",
            "credentials_configured_at": timezone.now(),
            **overrides,
        }

    def test_saves_supported_connection(self):
        connection = OverseasWarehouseConnection(**self.connection_data())
        connection.full_clean()
        connection.save()
        connection.refresh_from_db()

        self.assertEqual(connection.provider_code, "yc")
        self.assertEqual(connection.get_provider_code_display(), "元仓")
        self.assertTrue(connection.is_active)
        self.assertIsNotNone(connection.created_at)
        self.assertIsNotNone(connection.updated_at)
        self.assertEqual(str(connection), "主账号")

    def test_model_validation_rejects_missing_or_unknown_provider(self):
        for value in ("", "unknown_provider"):
            with self.subTest(provider_code=value):
                connection = OverseasWarehouseConnection(
                    **self.connection_data(provider_code=value),
                )
                with self.assertRaises(ValidationError) as error:
                    connection.full_clean()
                self.assertIn("provider_code", error.exception.message_dict)

    def test_database_rejects_unknown_provider_and_empty_ciphertext(self):
        # objects.create 不会自动调用 full_clean，这里直接验证数据库会拒绝坏数据。
        for overrides in (
            {"provider_code": "unknown_provider"},
            {"credential_ciphertext": ""},
        ):
            with self.subTest(overrides=overrides):
                with self.assertRaises(IntegrityError), transaction.atomic():
                    OverseasWarehouseConnection.objects.create(
                        **self.connection_data(**overrides),
                    )

    def test_same_provider_allows_multiple_names_but_rejects_duplicates(self):
        OverseasWarehouseConnection.objects.create(**self.connection_data())
        OverseasWarehouseConnection.objects.create(
            **self.connection_data(name="备用账号"),
        )
        with self.assertRaises(IntegrityError), transaction.atomic():
            OverseasWarehouseConnection.objects.create(**self.connection_data())
