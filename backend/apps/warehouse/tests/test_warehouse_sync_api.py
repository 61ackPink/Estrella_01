"""
-*- coding: utf-8 -*-
@File  : test_warehouse_sync_api.py
@Author: 61ackPink
@Time  : 2026/12/8
@Desc  : 仓库同步接口的权限、保存和操作日志测试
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
from apps.warehouse.models.warehouse import Warehouse


class WarehouseSyncAPITests(APITestCase):
    def setUp(self):
        key_patch = patch.dict(
            os.environ,
            {"INTEGRATIONS_CREDENTIAL_KEY": Fernet.generate_key().decode("ascii")},
        )
        key_patch.start()
        self.addCleanup(key_patch.stop)

        self.role = Role.objects.create(name="仓库同步角色", code="warehouse_sync_tester")
        user = User.objects.create(
            username="warehousesynctester", nickname="测试用户",
            role=self.role, status=User.Status.ACTIVE,
        )
        self.permission = Permission.objects.create(
            code="warehouse.catalog.sync", name="同步仓库清单",
        )
        self.connection = IntegrationConnection.objects.create(
            name="仓库同步测试连接",
            provider_code="yc",
            credential_ciphertext=encrypt_credentials({
                "app_key": "mock-key", "app_secret": "mock-secret",
            }),
        )
        self.url = reverse("warehouse:warehouse-sync", args=[self.connection.pk])
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {create_access_token(user)}")

    def test_denial_audits_connection_without_calling_provider(self):
        with patch.object(YcClient, "auth_post") as request:
            self.assertEqual(self.client.post(self.url).status_code, 403)
            request.assert_not_called()

        log = OperationLog.objects.get(action="warehouse.catalog.sync", failure_code="rbac_permission_denied")
        self.assertEqual(log.target_id, str(self.connection.pk))

    def test_sync_creates_once_and_records_each_success(self):
        self.role.permissions.add(self.permission)
        rows = {"data": [{"code": "055", "name": "测试仓", "siteCode": "TH"}]}
        with patch.object(YcClient, "auth_post", return_value=rows) as request:
            for added_count in (1, 0):
                response = self.client.post(self.url)
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.json()["data"], {
                    "added_count": added_count, "updated_count": 0, "missing_codes": [],
                })
            self.assertEqual(request.call_count, 2)

        warehouse = Warehouse.objects.get(connection=self.connection)
        self.assertEqual(warehouse.warehouse_code, "055")
        logs = OperationLog.objects.filter(action="warehouse.sync_catalog").order_by("pk")
        self.assertEqual(list(logs.values_list("changes", flat=True)), [
            {"added_count": 1, "updated_count": 0, "missing_count": 0},
            {"added_count": 0, "updated_count": 0, "missing_count": 0},
        ])

    def test_provider_error_does_not_modify_local_warehouses(self):
        self.role.permissions.add(self.permission)
        warehouse = Warehouse.objects.create(connection=self.connection, warehouse_code="055", name="原仓库")
        for code, http_status in (("yc_request_failed", 502), ("yc_timeout", 504)):
            with self.subTest(code=code):
                with patch.object(YcClient, "auth_post", side_effect=YcRequestsError(code, "internal-error")):
                    response = self.client.post(self.url)
                self.assertNotContains(response, "internal-error", status_code=http_status)
        warehouse.refresh_from_db()
        self.assertEqual(warehouse.name, "原仓库")
        self.assertFalse(OperationLog.objects.filter(action="warehouse.sync_catalog").exists())

    def test_connection_change_during_query_returns_conflict(self):
        self.role.permissions.add(self.permission)

        def disable_connection(*args, **kwargs):
            IntegrationConnection.objects.filter(pk=self.connection.pk).update(is_active=False)
            return {"data": [{"code": "055", "name": "旧结果", "siteCode": "TH"}]}

        with patch.object(YcClient, "auth_post", side_effect=disable_connection):
            response = self.client.post(self.url)
        self.assertEqual(response.status_code, 409)
        self.assertFalse(Warehouse.objects.filter(connection=self.connection).exists())

    def test_body_missing_and_disabled_connection_stop_before_query(self):
        self.role.permissions.add(self.permission)
        missing_url = reverse("warehouse:warehouse-sync", args=[self.connection.pk + 1])
        with patch.object(YcClient, "auth_post") as request:
            self.assertEqual(self.client.post(self.url, {"unexpected": True}, format="json").status_code, 400)
            self.assertEqual(self.client.post(missing_url).status_code, 404)
            self.connection.is_active = False
            self.connection.save(update_fields=["is_active"])
            self.assertEqual(self.client.post(self.url).status_code, 400)
            request.assert_not_called()
