"""
-*- coding: utf-8 -*-
@File  : test_07_warehouse_sync_api.py
@Author: 61ackPink
@Time  : 2026/12/01
@Desc  : 验证仓库同步接口、清单变更和失败后的数据保护
"""

import os
from unittest.mock import patch

from cryptography.fernet import Fernet
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from apps.audit.models import OperationLog
from apps.overseas_warehouse.exceptions import ConnectionServiceError
from apps.overseas_warehouse.models import DisabledWarehouse
from apps.overseas_warehouse.services.connection_service import create_connection, update_connection
from apps.users.models import User
from apps.users.services.token_service import create_access_token


SYNC_ACTION = "overseas_warehouse_connections.sync_warehouses"
APP_SECRET = "sync-test-secret"


class WarehouseSyncAPITests(TestCase):
    """通过正式路由和模拟服务商清单验证同步结果。"""

    def setUp(self):
        """准备一条启用连接、根管理员和可替换的仓库清单。"""
        self.enterContext(patch.dict(os.environ, {"OVERSEAS_WAREHOUSE_CREDENTIAL_KEY": Fernet.generate_key().decode()}))
        self.connection = create_connection(provider_code="yc", name="测试连接", app_key="example-key", app_secret=APP_SECRET)
        self.url = f"/api/overseas-warehouse/connections/{self.connection.pk}/warehouses/sync/"
        admin = User.objects.create(username="warehouse-sync-root", is_root=True, status=User.Status.ACTIVE)
        self.client = APIClient()
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {create_access_token(admin)}")
        self.read_warehouses = self.enterContext(patch(
            "apps.overseas_warehouse.providers.yc.adapter.YuanCangAdapter.list_warehouses",
        ))
        self.warehouse = {"warehouse_code": "055", "name": "泰国仓", "site_code": "TH"}
        self.read_warehouses.return_value = [self.warehouse]

    def test_repeated_sync_adds_and_retires_warehouses_without_changing_switches(self):
        """重复同步沿用原记录，新增和撤仓只改服务商清单，本地开关仍保留。"""
        self.assertEqual(self.client.post(self.url).status_code, 200)
        original = self.connection.synced_warehouses.get()
        DisabledWarehouse.objects.create(connection=self.connection, warehouse_code="055")
        for _ in range(2):
            response = self.client.post(self.url)
            self.assertEqual(response.status_code, 200)
            self.assertEqual(set(response.json()["data"]), {"synced_at", "warehouse_count"})
            self.assertEqual(response.json()["data"]["warehouse_count"], 1)
            self.assertEqual(self.connection.synced_warehouses.get().pk, original.pk)

        self.read_warehouses.return_value = [{"warehouse_code": "008", "name": "马来仓", "site_code": "MY"}]
        self.assertEqual(self.client.post(self.url).status_code, 200)
        self.assertEqual(dict(self.connection.synced_warehouses.values_list("warehouse_code", "is_available")), {
            "055": False, "008": True,
        })
        log = OperationLog.objects.filter(action=SYNC_ACTION, result="success").latest("pk")
        self.assertEqual(log.summary, "同步了海外仓连接【测试连接】的仓库清单")
        self.assertEqual(log.target_id, str(self.connection.pk))
        self.assertEqual(log.changes, {"warehouse_count": 1, "removed_warehouse_count": 1})

        self.read_warehouses.return_value = [{**self.warehouse, "name": "泰国新仓名"}]
        self.assertEqual(self.client.post(self.url).status_code, 200)
        original.refresh_from_db()
        self.assertTrue(original.is_available)
        self.assertEqual(original.name, "泰国新仓名")
        self.assertTrue(DisabledWarehouse.objects.filter(connection=self.connection, warehouse_code="055").exists())
        self.assertNotIn(APP_SECRET, str(log.changes))

    def test_timeout_keeps_previous_list_and_empty_success_updates_it(self):
        """超时保留上次成功的清单和时间，合法空清单会把之前的仓标为不可用。"""
        self.assertEqual(self.client.post(self.url).status_code, 200)
        self.connection.refresh_from_db()
        old_time = self.connection.warehouses_synced_at
        self.read_warehouses.side_effect = ConnectionServiceError("yc_timeout", "元仓请求超时，请稍后重试。")
        response = self.client.post(self.url)
        self.assertEqual(response.status_code, 504)
        self.assertEqual(response.json()["errors"]["code"], "yc_timeout")
        self.connection.refresh_from_db()
        self.assertEqual(self.connection.warehouses_synced_at, old_time)
        self.assertTrue(self.connection.synced_warehouses.get().is_available)
        self.assertTrue(OperationLog.objects.filter(action=SYNC_ACTION, result="failed", failure_code="yc_timeout").exists())

        self.read_warehouses.side_effect = None
        self.read_warehouses.return_value = []
        response = self.client.post(self.url)
        self.assertEqual(response.json()["data"]["warehouse_count"], 0)
        self.assertFalse(self.connection.synced_warehouses.get().is_available)

    def test_changed_credentials_drop_old_list_and_reject_result_in_flight(self):
        """同步途中换了凭据，旧账号的仓不能写回，已保存的旧清单也要失效。"""
        self.assertEqual(self.client.post(self.url).status_code, 200)

        def change_credentials_then_return():
            """模拟等待服务商响应时另一个请求替换了凭据。"""
            update_connection(connection_id=self.connection.pk, app_key="new-key", app_secret="new-secret")
            return [self.warehouse]

        self.read_warehouses.side_effect = change_credentials_then_return
        response = self.client.post(self.url)
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json()["errors"]["code"], "connection_changed")
        self.connection.refresh_from_db()
        self.assertIsNone(self.connection.warehouses_synced_at)
        self.assertFalse(self.connection.synced_warehouses.get().is_available)

    def test_audit_failure_rolls_back_warehouse_changes(self):
        """同步成功日志写不进去时，清单和时间也一起回滚。"""
        with patch(
            "apps.overseas_warehouse.services.warehouse_sync_service.create_operation_log",
            side_effect=RuntimeError(APP_SECRET),
        ), self.assertLogs("apps.overseas_warehouse", level="ERROR") as logs:
            response = self.client.post(self.url)
        self.assertEqual(response.status_code, 500)
        self.assertNotIn(APP_SECRET, str([response.json(), logs.output]))
        self.connection.refresh_from_db()
        self.assertIsNone(self.connection.warehouses_synced_at)
        self.assertFalse(self.connection.synced_warehouses.exists())

    def test_late_sync_cannot_overwrite_another_successful_sync(self):
        """另一次同步先完成时，迟到的清单不能覆盖它。"""
        synced_at = timezone.now()

        def finish_other_sync_then_return():
            """模拟另一个请求已经保存新清单，当前服务商才返回旧清单。"""
            self.connection.synced_warehouses.create(warehouse_code="008", warehouse_code_key="008")
            self.connection.warehouses_synced_at = synced_at
            self.connection.save(update_fields=["warehouses_synced_at"])
            return [self.warehouse]

        self.read_warehouses.side_effect = finish_other_sync_then_return
        response = self.client.post(self.url)
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json()["errors"]["code"], "warehouse_sync_conflict")
        self.assertEqual(self.connection.synced_warehouses.get().warehouse_code, "008")

    def test_requires_management_permission_and_rejects_request_body(self):
        """浏览器不能提交仓库资料，普通登录用户也不能发起同步。"""
        self.assertEqual(self.client.post(self.url, {"warehouse_code": "055"}, format="json").status_code, 400)
        other = User.objects.create(username="warehouse-sync-reader", status=User.Status.ACTIVE)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {create_access_token(other)}")
        self.assertEqual(self.client.post(self.url).status_code, 403)
        self.read_warehouses.assert_not_called()
