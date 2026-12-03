"""
-*- coding: utf-8 -*-
@File  : test_02_credential_service.py
@Author: 61ackPink
@Time  : 2026/11/30
@Desc  : 验证凭据加密、保留、替换以及失败保护
"""

import os
from datetime import timedelta
from unittest.mock import patch

from cryptography.fernet import Fernet
from django.test import TestCase

from apps.overseas_warehouse.exceptions import ConnectionServiceError
from apps.overseas_warehouse.models import OverseasWarehouseConnection
from apps.overseas_warehouse.services.connection_access import build_provider_adapter
from apps.overseas_warehouse.services.connection_service import (
    create_connection,
    read_credentials,
    update_connection,
)


KEY_SETTING = "OVERSEAS_WAREHOUSE_CREDENTIAL_KEY"
APP_KEY = "test-key-never-store-in-plaintext"
APP_SECRET = "test-secret-never-store-in-plaintext"


class CredentialServiceTests(TestCase):
    def setUp(self):
        """给当前测试注入临时主密钥，测试结束后恢复原环境。"""
        self.enterContext(patch.dict(os.environ, {KEY_SETTING: Fernet.generate_key().decode()}))

    def create(self, **overrides):
        """用默认假凭据创建连接，需要验证异常时可覆盖单个参数。"""
        values = {
            "provider_code": "yc",
            "name": "主账号",
            "app_key": APP_KEY,
            "app_secret": APP_SECRET,
            **overrides,
        }
        return create_connection(**values)

    def test_stores_only_ciphertext_and_reads_original_values(self):
        """验证数据库保存的是密文，内部读取可以还原原值。"""
        connection = self.create()
        connection.refresh_from_db()
        credentials = read_credentials(connection)
        self.assertEqual(credentials.app_key, APP_KEY)
        self.assertEqual(credentials.app_secret, APP_SECRET)
        for value in (APP_KEY, APP_SECRET):
            self.assertNotIn(value, connection.credential_ciphertext)
            self.assertNotIn(value, repr(credentials))

    def test_unknown_provider_is_rejected_without_reading_credentials(self):
        """传入未接入的服务商时直接报错，凭据读取不会被调用。"""
        connection = OverseasWarehouseConnection(provider_code="unknown")
        with patch("apps.overseas_warehouse.services.connection_access.read_credentials") as read:
            with self.assertRaises(ConnectionServiceError) as error:
                build_provider_adapter(connection)
        self.assertEqual(error.exception.code, "provider_unsupported")
        read.assert_not_called()

    def test_ordinary_update_keeps_credentials_without_master_key(self):
        """验证只改名称和状态时无需主密钥，原凭据和设置时间会保留。"""
        connection = self.create()
        with patch.dict(os.environ, {KEY_SETTING: ""}):
            changed = update_connection(
                connection_id=connection.pk, name="新名字", is_active=False,
                app_key=" ", app_secret="",
            )
        self.assertEqual(changed.name, "新名字")
        self.assertFalse(changed.is_active)
        self.assertEqual(changed.credential_ciphertext, connection.credential_ciphertext)
        self.assertEqual(changed.credentials_configured_at, connection.credentials_configured_at)

    def test_replaces_pair_and_records_new_configuration_time(self):
        """验证成对替换后能读到新凭据，并且设置时间会更新。"""
        connection = self.create()
        with patch(
            "apps.overseas_warehouse.services.connection_service.timezone.now",
            return_value=connection.credentials_configured_at + timedelta(seconds=1),
        ) as now:
            changed = update_connection(
                connection_id=connection.pk, app_key="new-test-key", app_secret="new-test-secret",
            )
        changed.refresh_from_db()
        self.assertNotEqual(changed.credential_ciphertext, connection.credential_ciphertext)
        self.assertEqual(changed.credentials_configured_at, now.return_value)
        credentials = read_credentials(changed)
        self.assertEqual((credentials.app_key, credentials.app_secret), ("new-test-key", "new-test-secret"))

    def test_invalid_input_does_not_write_or_expose_values(self):
        """验证只给一项会失败，旧配置不变，错误里也看不到凭据。"""
        connection = self.create()
        with self.assertRaises(ConnectionServiceError) as error:
            update_connection(connection_id=connection.pk, name="不应保存", app_key=APP_KEY)
        self.assertEqual(error.exception.code, "credentials_pair_required")
        self.assertNotIn(APP_KEY, str(error.exception))
        connection.refresh_from_db()
        self.assertEqual(connection.name, "主账号")
        self.assertEqual(read_credentials(connection).app_secret, APP_SECRET)

        with self.assertRaises(ConnectionServiceError) as error:
            self.create(app_secret="")
        self.assertEqual(error.exception.code, "credentials_pair_required")
        self.assertEqual(OverseasWarehouseConnection.objects.count(), 1)

    def test_missing_invalid_or_wrong_key_preserves_existing_record(self):
        """覆盖主密钥缺失、格式错误和拿错密钥三种情况。"""
        connection = self.create()
        for key, code in (
            ("", "credential_key_invalid"),
            ("invalid-key", "credential_key_invalid"),
            (Fernet.generate_key().decode(), "credentials_unreadable"),
        ):
            with self.subTest(code=code), patch.dict(os.environ, {KEY_SETTING: key}):
                with self.assertRaises(ConnectionServiceError) as error:
                    update_connection(
                        connection_id=connection.pk, name="不应保存",
                        app_key="replacement-key", app_secret="replacement-secret",
                    )
                self.assertEqual(error.exception.code, code)
                for sensitive in (APP_KEY, APP_SECRET, connection.credential_ciphertext, "replacement-secret"):
                    self.assertNotIn(sensitive, str(error.exception))
        unchanged = OverseasWarehouseConnection.objects.get(pk=connection.pk)
        self.assertEqual(unchanged.name, connection.name)
        self.assertEqual(unchanged.credential_ciphertext, connection.credential_ciphertext)
        self.assertEqual(unchanged.credentials_configured_at, connection.credentials_configured_at)

    def test_invalid_key_blocks_creation_and_corrupted_ciphertext_cannot_be_read(self):
        """验证坏密钥会阻止新建，损坏的密文也会返回安全错误。"""
        with patch.dict(os.environ, {KEY_SETTING: "invalid-key"}):
            with self.assertRaises(ConnectionServiceError) as error:
                self.create()
        self.assertEqual(error.exception.code, "credential_key_invalid")
        self.assertFalse(OverseasWarehouseConnection.objects.exists())

        connection = self.create()
        connection.credential_ciphertext = "corrupted-ciphertext"
        with self.assertRaises(ConnectionServiceError) as error:
            read_credentials(connection)
        self.assertEqual(error.exception.code, "credentials_unreadable")
        self.assertNotIn(connection.credential_ciphertext, str(error.exception))

    def test_duplicate_name_does_not_create_second_connection(self):
        """验证名称两侧带空格也无法绕过重名限制。"""
        self.create()
        with self.assertRaises(ConnectionServiceError) as error:
            self.create(name=" 主账号 ")
        self.assertEqual(error.exception.code, "connection_name_conflict")
        self.assertEqual(OverseasWarehouseConnection.objects.count(), 1)
