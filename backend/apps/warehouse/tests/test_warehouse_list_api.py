"""
-*- coding: utf-8 -*-
@File  : test_warehouse_list_api.py
@Author: 61ackPink
@Time : 2026/12/8
@Desc : 本地仓库清单接口的权限、分页和数据范围测试
"""

from django.urls import reverse
from rest_framework.test import APITestCase

from apps.integrations.models import IntegrationConnection
from apps.rbac.models import Permission, Role
from apps.users.models import User
from apps.users.services import create_access_token
from apps.warehouse.models.warehouse import Warehouse


class WarehouseListAPITests(APITestCase):
    def setUp(self):
        self.role = Role.objects.create(name="仓库查看角色", code="warehouse_reader")
        user = User.objects.create(
            username="warehousereader", nickname="测试用户",
            role=self.role, status=User.Status.ACTIVE,
        )
        self.permission = Permission.objects.create(
            code="warehouse.catalog.view", name="查看仓库清单",
        )
        self.connection = IntegrationConnection.objects.create(
            name="仓库清单测试连接", provider_code="yc", credential_ciphertext="dummy",
        )
        self.url = reverse("warehouse:warehouse-list", args=[self.connection.pk])
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {create_access_token(user)}")

    def test_sync_permission_alone_cannot_view_catalog(self):
        sync_permission = Permission.objects.create(
            code="warehouse.catalog.sync", name="同步仓库清单",
        )
        self.role.permissions.add(sync_permission)
        self.assertEqual(self.client.get(self.url).status_code, 403)

    def test_catalog_lists_only_selected_connection_and_includes_disabled_warehouses(self):
        self.role.permissions.add(self.permission)
        other_connection = IntegrationConnection.objects.create(
            name="另一个连接", provider_code="yc", credential_ciphertext="dummy",
        )
        Warehouse.objects.create(connection=self.connection, warehouse_code="056")
        disabled = Warehouse.objects.create(
            connection=self.connection, warehouse_code="055",
            name="停用仓库", site_code="TH", is_enabled=False,
        )
        Warehouse.objects.create(connection=other_connection, warehouse_code="001")

        response = self.client.get(self.url, {"page_size": 1})
        self.assertEqual(response.status_code, 200)
        data = response.json()["data"]
        self.assertEqual(data["count"], 2)
        self.assertEqual(data["total_pages"], 2)
        self.assertEqual(data["results"], [{
            "id": disabled.pk, "warehouse_code": "055", "name": "停用仓库",
            "site_code": "TH", "is_enabled": False,
        }])

    def test_empty_catalog_and_nonexistent_connection_are_distinct(self):
        self.role.permissions.add(self.permission)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["data"]["results"], [])

        missing_url = reverse("warehouse:warehouse-list", args=[self.connection.pk + 1])
        self.assertEqual(self.client.get(missing_url).status_code, 404)
