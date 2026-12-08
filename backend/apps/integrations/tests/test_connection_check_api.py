"""
-*- coding: utf-8 -*-
@File  : test_connection_check_api.py
@Author: 61ackPink
@Time  : 2026/12/8
@Desc  : 测试已保存连接的接口、权限和操作日志
"""

import os
from unittest.mock import patch

from cryptography.fernet import Fernet
from django.urls import reverse
from rest_framework.test import APITestCase

from apps.audit.models import OperationLog
from apps.integrations.models import IntegrationConnection
from apps.integrations.services.credential_crypto import encrypt_credentials
from apps.integrations.warehouse.yc.api.client import YcClient, YcRequestsError
from apps.rbac.models import Permission, Role
from apps.users.models import User
from apps.users.services import create_access_token


class ConnectionCheckAPITests(APITestCase):
    def setUp(self):
        key = Fernet.generate_key().decode("ascii")
        key_patch = patch.dict(os.environ, {"INTEGRATIONS_CREDENTIAL_KEY": key})
        key_patch.start()
        self.addCleanup(key_patch.stop)

        self.role = Role.objects.create(name="连接测试角色", code="connection_tester")
        self.user = User.objects.create(
            username="connectiontester", nickname="测试用户",
            role=self.role, status=User.Status.ACTIVE,
        )
        self.permission = Permission.objects.create(
            code="integrations.connection.test", name="测试第三方连接",
        )
        self.connection = IntegrationConnection.objects.create(
            name="测试连接",
            provider_code="yc",
            credential_ciphertext=encrypt_credentials({
                "app_key": "mock-key", "app_secret": "mock-secret",
            }),
        )
        self.url = reverse("integrations:connection-test", args=[self.connection.pk])
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {create_access_token(self.user)}")

    def test_permission_denial_records_connection_id(self):
        with patch.object(YcClient, "post") as post:
            self.assertEqual(self.client.post(self.url).status_code, 403)
            post.assert_not_called()

        log = OperationLog.objects.get(
            action="integrations.connection.test", failure_code="rbac_permission_denied",
        )
        self.assertEqual(log.target_id, str(self.connection.pk))
        self.assertEqual(log.changes, {"required_permission": self.permission.code})

    def test_each_success_authorizes_again_and_only_returns_status(self):
        self.role.permissions.add(self.permission)
        with patch.object(YcClient, "post", return_value={
            "data": {"token": "mock-token", "tokenType": "Bearer"},
        }) as post:
            for _ in range(2):
                response = self.client.post(self.url)
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.json()["data"], {"connected": True})
            self.assertEqual(post.call_count, 2)

        logs = OperationLog.objects.filter(
            action="integration_connections.test", result=OperationLog.Result.SUCCESS,
        )
        self.assertEqual(logs.count(), 2)
        for log in logs:
            self.assertEqual(log.target_name, self.connection.name)
            self.assertEqual(log.changes, {})

    def test_rejection_and_timeout_return_fixed_messages(self):
        self.role.permissions.add(self.permission)
        cases = (
            (YcRequestsError("yc_http_error", "internal-detail", http_status=401),
             400, "connection_test_credentials_rejected"),
            (YcRequestsError("yc_timeout", "internal-detail"),
             504, "connection_test_timeout"),
        )
        for error, http_status, failure_code in cases:
            with self.subTest(failure_code=failure_code):
                with patch.object(YcClient, "post", side_effect=error):
                    response = self.client.post(self.url)
                self.assertEqual(response.status_code, http_status)
                self.assertEqual(response.json()["errors"]["code"], failure_code)
                self.assertNotContains(response, "internal-detail", status_code=http_status)
                log = OperationLog.objects.get(action="integration_connections.test", failure_code=failure_code)
                self.assertEqual(log.target_id, str(self.connection.pk))
                self.assertNotIn("internal-detail", log.failure_message)

    def test_body_and_missing_or_inactive_connections_stop_before_authorization(self):
        self.role.permissions.add(self.permission)
        missing_url = reverse("integrations:connection-test", args=[self.connection.pk + 1])
        with patch.object(YcClient, "post") as post:
            self.assertEqual(self.client.post(self.url, {"unexpected": True}, format="json").status_code, 400)
            self.assertEqual(self.client.post(missing_url).status_code, 404)
            self.connection.is_active = False
            self.connection.save(update_fields=["is_active"])
            self.assertEqual(self.client.post(self.url).status_code, 400)
            post.assert_not_called()

    def test_connection_changed_during_authorization_returns_conflict(self):
        self.role.permissions.add(self.permission)

        def disable_connection(*args, **kwargs):
            IntegrationConnection.objects.filter(pk=self.connection.pk).update(is_active=False)
            return {"data": {"token": "mock-token", "tokenType": "Bearer"}}

        with patch.object(YcClient, "post", side_effect=disable_connection):
            response = self.client.post(self.url)
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json()["errors"]["code"], "connection_test_changed")
