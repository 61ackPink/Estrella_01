"""第三方连接凭据的分组更新和操作日志。"""

import os
from unittest.mock import patch

from cryptography.fernet import Fernet
from django.core.exceptions import ValidationError
from django.urls import reverse
from rest_framework.test import APITestCase

from apps.audit.models import OperationLog
from apps.integrations.models import IntegrationConnection
from apps.integrations.services.connections import (
    load_connection_access,
    update_connection_credentials,
)
from apps.integrations.services.credential_crypto import encrypt_credentials
from apps.rbac.models import Permission, Role
from apps.users.models import User
from apps.users.services import create_access_token


class ConnectionCredentialTests(APITestCase):
    def setUp(self):
        key = Fernet.generate_key().decode("ascii")
        key_patch = patch.dict(os.environ, {"INTEGRATIONS_CREDENTIAL_KEY": key})
        key_patch.start()
        self.addCleanup(key_patch.stop)

        # 从旧版未分组的凭据开始，验证已有连接能直接补充网页登录信息。
        self.api = {"app_key": "mock-key", "app_secret": "mock-secret"}
        self.web = {"username": "mock-user", "password": "mock-password"}
        self.connection = IntegrationConnection.objects.create(
            name="测试连接",
            provider_code="yc",
            credential_ciphertext=encrypt_credentials(self.api),
        )

    def update(self, credentials):
        return update_connection_credentials(
            connection_id=self.connection.pk,
            credentials=credentials,
        )

    def test_add_web_preserves_api_and_version(self):
        before = load_connection_access(self.connection.pk)
        updated = self.update({"web": self.web})
        self.assertEqual(updated.pk, self.connection.pk)
        self.assertEqual(load_connection_access(updated.pk)[1:], before[1:])
        self.assertEqual(load_connection_access(updated.pk, auth_type="web")[1], self.web)

        log = OperationLog.objects.get(action="integration_connections.credentials")
        self.assertEqual(log.changes, {"credentials_replaced": True})
        self.assertEqual(log.target_id, str(updated.pk))

    def test_replace_both_groups_then_only_api(self):
        api = {"app_key": "new-key", "app_secret": "new-secret"}
        self.update({"api": api, "web": self.web})
        self.assertEqual(load_connection_access(self.connection.pk)[1], api)
        before = load_connection_access(self.connection.pk, auth_type="web")
        self.update({"api": self.api})
        self.assertEqual(load_connection_access(self.connection.pk)[1], self.api)
        self.assertEqual(load_connection_access(self.connection.pk, auth_type="web")[1:], before[1:])

    def test_invalid_groups_leave_credentials_unchanged(self):
        saved = self.update({"web": self.web})
        for credentials in ({}, {"unknown": {}}, {"api": {"app_key": "new"}}, {"web": {"username": "new"}}):
            with self.subTest(credentials=list(credentials)), self.assertRaises(ValidationError):
                self.update(credentials)

        self.connection.refresh_from_db()
        self.assertEqual(self.connection.credential_ciphertext, saved.credential_ciphertext)
        self.assertEqual(OperationLog.objects.count(), 1)

    def test_unchanged_credentials_skip_save_and_log(self):
        self.update({"api": self.api})
        saved = IntegrationConnection.objects.get(pk=self.connection.pk)
        self.assertEqual(saved.credential_ciphertext, self.connection.credential_ciphertext)
        self.assertFalse(OperationLog.objects.exists())

    def test_log_failure_rolls_back_credentials(self):
        with patch("apps.integrations.services.connections.create_operation_log", side_effect=RuntimeError):
            with self.assertRaises(RuntimeError):
                self.update({"web": self.web})

        saved = IntegrationConnection.objects.get(pk=self.connection.pk)
        self.assertEqual(saved.credential_ciphertext, self.connection.credential_ciphertext)

    def patch_credentials(self, data, permission_code="integrations.connection.credentials"):
        role, _ = Role.objects.get_or_create(code="credential_editor", defaults={"name": "凭据测试角色"})
        permission, _ = Permission.objects.get_or_create(code=permission_code, defaults={"name": permission_code})
        role.permissions.set([permission])
        user, _ = User.objects.get_or_create(
            username="credentialeditor",
            defaults={"nickname": "测试用户", "role": role, "status": User.Status.ACTIVE},
        )
        url = reverse("integrations:connection-credentials", args=[self.connection.pk])
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {create_access_token(user)}")
        return self.client.patch(url, data, format="json")

    def test_patch_requires_separate_permission(self):
        response = self.patch_credentials({"credentials": {"web": self.web}}, "integrations.connection.update")
        self.assertEqual(response.status_code, 403)
        log = OperationLog.objects.get(failure_code="rbac_permission_denied")
        self.assertEqual(log.target_id, str(self.connection.pk))
        self.assertEqual(log.action, "integrations.connection.credentials")

    def test_patch_returns_only_public_fields(self):
        response = self.patch_credentials({"credentials": {"web": self.web}})
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(set(payload["data"]), {"id", "name", "provider_code", "is_active"})
        self.assertEqual(load_connection_access(self.connection.pk, auth_type="web")[1], self.web)
        self.assertEqual(OperationLog.objects.get().operator_username, "credentialeditor")

    def test_patch_rejects_invalid_data(self):
        for data in ({"credentials": {"web": {"username": "sample"}}}, {"credentials": {}, "name": "new"}):
            self.assertEqual(self.patch_credentials(data).status_code, 400)
        self.assertFalse(OperationLog.objects.exists())

    def test_patch_handles_unreadable_credentials_and_missing_connection(self):
        data = {"credentials": {"web": self.web}}
        with patch.dict(os.environ, {"INTEGRATIONS_CREDENTIAL_KEY": ""}):
            self.assertEqual(self.patch_credentials(data).status_code, 503)
        IntegrationConnection.objects.filter(pk=self.connection.pk).delete()
        self.assertEqual(self.patch_credentials(data).status_code, 404)
