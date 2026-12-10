from unittest.mock import patch

from django.urls import reverse
from rest_framework.test import APITestCase

from apps.audit.models import OperationLog
from apps.integrations.models import IntegrationConnection
from apps.rbac.models import Permission, Role
from apps.users.models import User
from apps.users.services import create_access_token
from apps.warehouse.models.warehouse import Warehouse
from apps.warehouse.services.sync_service import sync_catalog


class WarehouseStatusAPITests(APITestCase):
    permission_code = "warehouse.catalog.change_status"

    def setUp(self):
        self.role = Role.objects.create(name="仓库管理角色", code="warehouse_manager")
        user = User.objects.create(
            username="warehousemanager", nickname="测试用户",
            role=self.role, status=User.Status.ACTIVE,
        )
        self.permission = Permission.objects.create(
            code=self.permission_code, name="修改仓库启停状态",
        )
        self.connection = IntegrationConnection.objects.create(
            name="仓库启停测试连接", provider_code="yc", credential_ciphertext="dummy",
        )
        self.warehouse = Warehouse.objects.create(
            connection=self.connection, warehouse_code="055", name="测试仓库",
        )
        self.url = reverse("warehouse:warehouse-status", args=[self.connection.pk, self.warehouse.pk])
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {create_access_token(user)}")

    def test_view_permission_alone_cannot_change_status(self):
        self.role.permissions.add(Permission.objects.create(code="warehouse.catalog.view", name="查看仓库清单"))

        response = self.client.patch(self.url, {"is_enabled": False}, format="json")

        self.assertEqual(response.status_code, 403)
        self.warehouse.refresh_from_db()
        self.assertTrue(self.warehouse.is_enabled)
        self.assertTrue(OperationLog.objects.filter(
            module="rbac", action=self.permission_code, target_type="warehouse", target_id=str(self.warehouse.pk),
        ).exists())

    def test_status_can_be_disabled_and_enabled_and_sync_preserves_it(self):
        self.role.permissions.add(self.permission)
        logs = OperationLog.objects.filter(module="warehouse", action=self.permission_code)

        response = self.client.patch(self.url, {"is_enabled": False}, format="json")
        self.assertEqual(response.status_code, 200)
        self.assertIs(response.json()["data"]["is_enabled"], False)
        log = logs.get()
        self.assertEqual(log.changes, {"is_enabled": {"before": True, "after": False}})
        self.assertIn("停用", log.summary)

        response = self.client.patch(self.url, {"is_enabled": False}, format="json")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(logs.count(), 1)

        sync_catalog(self.connection, [{"warehouse_code": "055", "name": "同步后仓库", "site_code": "TH"}])
        self.warehouse.refresh_from_db()
        self.assertEqual(self.warehouse.name, "同步后仓库")
        self.assertFalse(self.warehouse.is_enabled)

        response = self.client.patch(self.url, {"is_enabled": True}, format="json")
        self.assertEqual(response.status_code, 200)
        self.assertIs(response.json()["data"]["is_enabled"], True)
        self.warehouse.refresh_from_db()
        self.assertTrue(self.warehouse.is_enabled)

    def test_warehouse_cannot_be_changed_using_another_connection(self):
        self.role.permissions.add(self.permission)
        other_connection = IntegrationConnection.objects.create(
            name="另一条连接", provider_code="yc", credential_ciphertext="dummy",
        )
        url = reverse("warehouse:warehouse-status", args=[other_connection.pk, self.warehouse.pk])

        response = self.client.patch(url, {"is_enabled": False}, format="json")

        self.assertEqual(response.status_code, 404)
        self.warehouse.refresh_from_db()
        self.assertTrue(self.warehouse.is_enabled)

    def test_payload_accepts_only_a_json_boolean_for_status(self):
        self.role.permissions.add(self.permission)

        for payload in ({}, {"is_enabled": "false"}, {"is_enabled": False, "name": "其他名称"}):
            with self.subTest(payload=payload):
                self.assertEqual(self.client.patch(self.url, payload, format="json").status_code, 400)

        self.warehouse.refresh_from_db()
        self.assertTrue(self.warehouse.is_enabled)

    def test_status_change_is_rolled_back_when_audit_logging_fails(self):
        self.role.permissions.add(self.permission)

        with patch("apps.warehouse.services.status_service.create_operation_log", side_effect=RuntimeError):
            response = self.client.patch(self.url, {"is_enabled": False}, format="json")

        self.assertEqual(response.status_code, 500)
        self.warehouse.refresh_from_db()
        self.assertTrue(self.warehouse.is_enabled)
