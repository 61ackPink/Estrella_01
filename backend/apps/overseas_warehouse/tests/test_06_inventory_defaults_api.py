"""
-*- coding: utf-8 -*-
@File  : test_06_inventory_defaults_api.py
@Author: 61ackPink
@Time  : 2026/12/01
@Desc  : 验证默认账号、地区和仓库保存规则
"""

import os
from unittest.mock import patch

from cryptography.fernet import Fernet
from django.test import TestCase
from rest_framework.test import APIClient

from apps.audit.models import OperationLog
from apps.overseas_warehouse.models import DisabledWarehouse
from apps.overseas_warehouse.services.connection_service import create_connection, update_connection
from apps.overseas_warehouse.tests.warehouse_fixtures import seed_synced_warehouses
from apps.rbac.models import Permission, Role
from apps.users.models import User
from apps.users.services.token_service import create_access_token


BASE = "/api/overseas-warehouse/"
GLOBAL = f"{BASE}inventory-defaults/"
WAREHOUSES = [
    {"warehouse_code": "055", "name": "泰国仓", "site_code": "TH"},
    {"warehouse_code": "008", "name": "马来仓", "site_code": "MY"},
    {"warehouse_code": "009", "name": "马来备用仓", "site_code": "MY"},
]


class InventoryDefaultsAPITests(TestCase):
    """验证管理员保存、普通账号查看，以及使用本地清单校验默认仓。"""

    def setUp(self):
        """准备两条连接，其中主账号已有本地仓库清单。"""
        self.enterContext(patch.dict(os.environ, {
            "OVERSEAS_WAREHOUSE_CREDENTIAL_KEY": Fernet.generate_key().decode(),
        }))
        self.primary = create_connection(provider_code="yc", name="主账号", app_key="test-key", app_secret="test-secret")
        self.other = create_connection(provider_code="yc", name="备用账号", app_key="test-key", app_secret="test-secret")
        seed_synced_warehouses(self.primary, *WAREHOUSES)
        self.url = f"{BASE}connections/{self.primary.pk}/inventory-defaults/"
        self.client = APIClient()
        self.root = User.objects.create(username="defaults-root", is_root=True, status=User.Status.ACTIVE)
        self.authenticate(self.root)
        self.upstream = self.enterContext(patch(
            "apps.overseas_warehouse.providers.yc.adapter.YuanCangAdapter.list_warehouses",
        ))

    def authenticate(self, user):
        """通过 JWT 模拟指定账号发请求。"""
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {create_access_token(user)}")

    def save_local(self, site, warehouse):
        """按成组提交的约定发送地区和仓库，可用 null 清除。"""
        return self.client.patch(
            self.url, {"default_site_code": site, "default_warehouse_code": warehouse}, format="json",
        )

    def test_global_default_can_be_saved_and_deleted_connection_clears_it(self):
        """平台默认账号能重新读到，停用时标记不可用，删除后自动清除。"""
        empty = {"default_connection_id": None, "default_connection_available": False}
        self.assertEqual(self.client.get(GLOBAL).json()["data"], empty)
        selected = self.client.patch(GLOBAL, {"default_connection_id": self.primary.pk}, format="json")
        self.assertEqual(selected.status_code, 200)
        self.assertEqual(selected.json()["data"], {
            "default_connection_id": self.primary.pk, "default_connection_available": True,
        })
        self.assertEqual(self.client.get(GLOBAL).json()["data"], selected.json()["data"])
        update_connection(connection_id=self.primary.pk, is_active=False)
        self.assertEqual(self.client.get(GLOBAL).json()["data"], {
            "default_connection_id": self.primary.pk, "default_connection_available": False,
        })
        self.assertEqual(self.client.delete(f"{BASE}connections/{self.primary.pk}/").status_code, 200)
        self.assertEqual(self.client.get(GLOBAL).json()["data"], empty)
        self.upstream.assert_not_called()

    def test_defaults_are_saved_per_connection_and_can_be_cleared_without_erp(self):
        """地区和仓库按账号保存，保留前导零，清除时无需访问 ERP。"""
        result = self.save_local("MY", "008")
        self.assertEqual(result.status_code, 200)
        self.assertEqual(self.client.get(self.url).json()["data"], {
            "default_site_code": "MY", "default_warehouse_code": "008",
        })
        other_url = f"{BASE}connections/{self.other.pk}/inventory-defaults/"
        empty = {"default_site_code": None, "default_warehouse_code": None}
        self.assertEqual(self.client.get(other_url).json()["data"], empty)
        self.assertEqual(self.save_local("TH", None).status_code, 200)
        self.assertEqual(self.save_local(None, None).json()["data"], empty)
        self.upstream.assert_not_called()
        self.assertEqual(OperationLog.objects.filter(action="overseas_warehouse_defaults.update_connection").count(), 3)

    def test_rejects_wrong_region_disabled_warehouse_and_missing_region(self):
        """校验候选仓库必须启用并在所选地区，拒绝后保留原默认值。"""
        self.assertEqual(self.save_local("TH", "055").status_code, 200)
        DisabledWarehouse.objects.create(connection=self.primary, warehouse_code="008")
        for site, code, error in (
            ("TH", "008", "default_warehouse_unavailable"),
            ("MY", "008", "default_warehouse_unavailable"),
            ("VN", None, "default_site_unavailable"),
            (None, "055", "default_site_required"),
        ):
            with self.subTest(site=site, code=code):
                response = self.save_local(site, code)
                self.assertEqual(response.status_code, 400)
                self.assertEqual(response.json()["errors"]["code"], error)
        self.assertEqual(self.client.get(self.url).json()["data"], {
            "default_site_code": "TH", "default_warehouse_code": "055",
        })
        self.upstream.assert_not_called()

    def test_requires_synchronized_catalog_when_saving_default_warehouse(self):
        """尚未同步时不能设置默认仓，管理员仍可以清空旧默认值。"""
        self.url = f"{BASE}connections/{self.other.pk}/inventory-defaults/"
        response = self.save_local("TH", "055")
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json()["errors"]["code"], "warehouse_catalog_not_synced")
        self.assertEqual(self.save_local(None, None).status_code, 200)
        self.upstream.assert_not_called()

    def test_rejects_inactive_default_account_and_numeric_warehouse_code(self):
        """停用账号不能设为默认。仓库编码只接受文本。"""
        update_connection(connection_id=self.primary.pk, is_active=False)
        inactive = self.client.patch(GLOBAL, {"default_connection_id": self.primary.pk}, format="json")
        self.assertEqual(inactive.status_code, 400)
        self.assertEqual(inactive.json()["errors"]["code"], "connection_inactive")
        self.assertEqual(self.save_local("TH", 55).status_code, 400)
        self.upstream.assert_not_called()

    def test_viewer_can_only_read_defaults(self):
        """有查看权限的普通账号能读取默认值，但不能修改。"""
        role = Role.objects.create(name="只读", code="overseas_reader")
        role.permissions.add(Permission.objects.create(name="查看连接", code="overseas_warehouse.view"))
        viewer = User.objects.create(username="defaults-viewer", role=role, status=User.Status.ACTIVE)
        self.authenticate(viewer)
        self.assertEqual(self.client.get(GLOBAL).status_code, 200)
        self.assertEqual(self.client.get(self.url).status_code, 200)
        self.assertEqual(self.client.patch(GLOBAL, {"default_connection_id": None}, format="json").status_code, 403)
        self.assertEqual(self.save_local("TH", "055").status_code, 403)
        self.upstream.assert_not_called()
