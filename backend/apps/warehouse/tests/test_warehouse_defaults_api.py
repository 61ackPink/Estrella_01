"""
-*- coding: utf-8 -*-
@File  : test_warehouse_defaults_api.py
@Author: 61ackPink
@Time : 2026/12/8
@Desc : 默认仓库的权限、保存和启停规则测试
"""

from unittest.mock import patch

from django.urls import reverse
from rest_framework.test import APITestCase

from apps.audit.models import OperationLog
from apps.integrations.models import IntegrationConnection
from apps.rbac.models import Permission, Role
from apps.users.models import User
from apps.users.services import create_access_token
from apps.warehouse.models import Warehouse, WarehouseDefault


class WarehouseDefaultsAPITests(APITestCase):
    def setUp(self):
        self.role = Role.objects.create(name="默认仓库管理角色", code="warehouse_defaults_manager")
        user = User.objects.create(
            username="warehousedefaults", nickname="测试用户",
            role=self.role, status=User.Status.ACTIVE,
        )
        self.permissions = {
            code: Permission.objects.create(code=code, name=name)
            for code, name in (
                ("warehouse.catalog.view", "查看仓库清单"),
                ("warehouse.defaults.change", "修改默认仓库"),
                ("warehouse.catalog.change_status", "修改仓库启停状态"),
            )
        }
        self.connection = IntegrationConnection.objects.create(
            name="默认仓库测试连接", provider_code="yc", credential_ciphertext="dummy",
        )
        self.warehouse = Warehouse.objects.create(
            connection=self.connection, warehouse_code="055", name="测试仓库", site_code="TH",
        )
        self.url = reverse("warehouse:warehouse-default", args=[self.connection.pk])
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {create_access_token(user)}")

    def test_view_permission_does_not_allow_changing_defaults(self):
        self.assertEqual(self.client.get(self.url).status_code, 403)
        self.role.permissions.add(self.permissions["warehouse.catalog.view"])
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertIsNone(response.json()["data"]["default_warehouse"])

        response = self.client.patch(self.url, {"default_warehouse_id": self.warehouse.pk}, format="json")
        self.assertEqual(response.status_code, 403)
        self.assertFalse(WarehouseDefault.objects.exists())
        self.assertTrue(OperationLog.objects.filter(
            module="rbac", action="warehouse.defaults.change", target_id=str(self.connection.pk),
        ).exists())

    def test_set_replace_and_clear_defaults_and_log_only_changes(self):
        self.role.permissions.add(*self.permissions.values())
        logs = OperationLog.objects.filter(module="warehouse", action="warehouse.defaults.change")
        other_warehouse = Warehouse.objects.create(connection=self.connection, warehouse_code="008", site_code="MY")

        for warehouse in (self.warehouse, self.warehouse, other_warehouse):
            response = self.client.patch(self.url, {"default_warehouse_id": warehouse.pk}, format="json")
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json()["data"]["default_warehouse"]["id"], warehouse.pk)

        response = self.client.get(self.url)
        self.assertEqual(response.json()["data"]["default_warehouse"]["site_code"], "MY")
        self.assertEqual(logs.count(), 2)

        response = self.client.patch(self.url, {"default_warehouse_id": None}, format="json")
        self.assertEqual(response.status_code, 200)
        self.assertIsNone(response.json()["data"]["default_warehouse"])
        self.assertIsNone(self.client.get(self.url).json()["data"]["default_warehouse"])
        self.assertEqual(WarehouseDefault.objects.count(), 1)
        self.assertEqual(logs.count(), 3)
        self.assertEqual(logs.latest("pk").changes, {"default_warehouse_code": {"before": "008", "after": None}})

    def test_rejects_disabled_and_other_connections_warehouses(self):
        self.role.permissions.add(self.permissions["warehouse.defaults.change"])
        other_connection = IntegrationConnection.objects.create(
            name="另一条连接", provider_code="yc", credential_ciphertext="dummy",
        )
        other_warehouse = Warehouse.objects.create(connection=other_connection, warehouse_code="055")
        Warehouse.objects.filter(pk=self.warehouse.pk).update(is_enabled=False)

        for warehouse_id, code in ((self.warehouse.pk, 400), (other_warehouse.pk, 404)):
            with self.subTest(warehouse_id=warehouse_id):
                response = self.client.patch(self.url, {"default_warehouse_id": warehouse_id}, format="json")
                self.assertEqual(response.status_code, code)

        self.assertFalse(WarehouseDefault.objects.exists())

    def test_default_warehouse_must_be_cleared_before_disabling(self):
        self.role.permissions.add(*self.permissions.values())
        url = reverse("warehouse:warehouse-status", args=[self.connection.pk, self.warehouse.pk])
        self.assertEqual(
            self.client.patch(self.url, {"default_warehouse_id": self.warehouse.pk}, format="json").status_code, 200,
        )

        self.assertEqual(self.client.patch(url, {"is_enabled": False}, format="json").status_code, 409)
        self.warehouse.refresh_from_db()
        self.assertTrue(self.warehouse.is_enabled)
        self.assertEqual(self.client.patch(self.url, {"default_warehouse_id": None}, format="json").status_code, 200)
        self.assertEqual(self.client.patch(url, {"is_enabled": False}, format="json").status_code, 200)

    def test_missing_or_invalid_id_does_not_clear_default(self):
        self.role.permissions.add(self.permissions["warehouse.defaults.change"])
        defaults = WarehouseDefault.objects.create(connection=self.connection, default_warehouse=self.warehouse)

        for payload in ({}, {"default_warehouse_id": "1"}, {"default_warehouse_id": True}, {"default_warehouse_id": 0}):
            with self.subTest(payload=payload):
                self.assertEqual(self.client.patch(self.url, payload, format="json").status_code, 400)

        defaults.refresh_from_db()
        self.assertEqual(defaults.default_warehouse_id, self.warehouse.pk)

    def test_default_change_is_rolled_back_if_logging_fails(self):
        self.role.permissions.add(self.permissions["warehouse.defaults.change"])

        with patch("apps.warehouse.services.defaults_service.create_operation_log", side_effect=RuntimeError):
            response = self.client.patch(self.url, {"default_warehouse_id": self.warehouse.pk}, format="json")

        self.assertEqual(response.status_code, 500)
        self.assertFalse(WarehouseDefault.objects.exists())
