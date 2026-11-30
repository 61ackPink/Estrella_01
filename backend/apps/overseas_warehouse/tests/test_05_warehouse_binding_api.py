"""
-*- coding: utf-8 -*-
@File  : test_05_warehouse_binding_api.py
@Author: 61ackPink
@Time  : 2026/11/30
@Desc  : 验证仓库绑定、连接权限以及实际外键保护
"""

import json
import os
from unittest.mock import patch

from cryptography.fernet import Fernet
from django.db import IntegrityError, transaction
from django.test import TestCase
from rest_framework.test import APIClient

from apps.audit.models import OperationLog
from apps.overseas_warehouse.models import OverseasWarehouseBinding, OverseasWarehouseConnection
from apps.overseas_warehouse.services.connection_service import create_connection, update_connection
from apps.rbac.models import Permission, Role
from apps.users.models import User
from apps.users.services.token_service import create_access_token


CONNECTIONS_URL = "/api/overseas-warehouse/connections/"
ADAPTER_METHOD = "apps.overseas_warehouse.providers.yc.adapter.YuanCangAdapter.list_warehouses"
APP_SECRET = "warehouse-binding-test-secret"
WAREHOUSE = {"warehouse_code": "055", "name": "测试仓", "site_code": "TH"}


class WarehouseBindingAPITests(TestCase):
    """通过 API 验证从选仓保存到连接删除保护的链路。"""

    def setUp(self):
        """为测试创建加密连接、管理账号和模拟的元仓仓库清单。"""
        self.enterContext(patch.dict(os.environ, {
            "OVERSEAS_WAREHOUSE_CREDENTIAL_KEY": Fernet.generate_key().decode(),
        }))
        self.connection = self.make_connection("主账号")
        self.url = f"{CONNECTIONS_URL}{self.connection.pk}/warehouse-bindings/"
        self.client = APIClient()
        role = Role.objects.create(name="测试管理员", code="warehouse_manager")
        role.permissions.add(Permission.objects.create(
            name="管理海外仓连接", code="overseas_warehouse.manage_connections",
        ))
        self.authenticate(User.objects.create(username="binding-manager", role=role, status=User.Status.ACTIVE))
        self.upstream = self.enterContext(patch(ADAPTER_METHOD, return_value=[WAREHOUSE]))

    def make_connection(self, name):
        """保存一个元仓账号，让每条绑定都引用已存在的连接。"""
        return create_connection(provider_code="yc", name=name, app_key="test-app-key", app_secret=APP_SECRET)

    def authenticate(self, user):
        """使用真实项目 JWT 验证管理权限。"""
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {create_access_token(user)}")

    def bind(self, code="055", *, url=None):
        """按连接路径提交管理员选中的原始文本仓库编码。"""
        return self.client.post(url or self.url, {"warehouse_code": code}, format="json")

    def test_saved_binding_is_read_locally_and_protects_connection(self):
        """绑定后从数据库读取资料，删除连接时由真实外键挡住。"""
        result = self.bind()
        self.assertEqual(result.status_code, 201)
        saved = result.json()["data"]
        self.assertEqual(saved["warehouse_code"], "055")
        self.assertEqual(saved["warehouse_name"], "测试仓")
        self.assertEqual(saved["site_code"], "TH")
        self.assertEqual(saved["connection_id"], self.connection.pk)

        self.upstream.reset_mock()
        listed = self.client.get(self.url).json()["data"]
        self.assertEqual(listed["results"], [saved])
        self.upstream.assert_not_called()
        deleted = self.client.delete(f"{CONNECTIONS_URL}{self.connection.pk}/")
        self.assertEqual(deleted.status_code, 409)
        self.assertEqual(deleted.json()["errors"]["code"], "connection_in_use")
        self.assertTrue(OverseasWarehouseConnection.objects.filter(pk=self.connection.pk).exists())
        self.assertTrue(OverseasWarehouseBinding.objects.filter(pk=saved["id"]).exists())
        logged = OperationLog.objects.get(action="overseas_warehouse_bindings.create", result="success")
        self.assertEqual(logged.summary, "绑定了海外仓仓库【测试仓】")
        self.assertNotIn(APP_SECRET, json.dumps([saved, logged.changes]))
        self.assertNotIn(self.connection.credential_ciphertext, json.dumps([saved, logged.changes]))

    def test_duplicate_is_rejected_only_within_same_connection(self):
        """同一连接不能重复绑定，同编码仓库仍可属于另一个账号。"""
        self.assertEqual(self.bind().status_code, 201)
        duplicate = self.bind()
        self.assertEqual(duplicate.status_code, 409)
        self.assertEqual(duplicate.json()["errors"]["code"], "warehouse_already_bound")
        another = self.make_connection("备用账号")
        second = self.bind(url=f"{CONNECTIONS_URL}{another.pk}/warehouse-bindings/")
        self.assertEqual(second.status_code, 201)
        self.assertEqual(OverseasWarehouseBinding.objects.count(), 2)
        # 直接写模型绕过接口时，数据库也会拒绝同一连接的重复编码。
        with self.assertRaises(IntegrityError), transaction.atomic():
            OverseasWarehouseBinding.objects.create(connection=self.connection, warehouse_code="055")

    def test_unavailable_warehouse_and_forged_metadata_are_rejected(self):
        """拒绝连接未开通的仓，也拒绝用请求体伪造名称或站点。"""
        result = self.bind("999")
        self.assertEqual(result.status_code, 400)
        self.assertEqual(result.json()["errors"]["code"], "warehouse_not_available")
        self.upstream.reset_mock()
        for fields in ({"warehouse_code": 55}, {"warehouse_code": "055", "site_code": APP_SECRET}):
            response = self.client.post(self.url, fields, format="json")
            self.assertEqual(response.status_code, 400)
            self.assertNotIn(APP_SECRET, response.content.decode())
        self.upstream.assert_not_called()
        self.assertFalse(OverseasWarehouseBinding.objects.exists())

    def test_connection_changed_while_checking_cannot_save_binding(self):
        """模拟查仓过程中换了凭据，防止把旧账号的仓保存到新账号。"""
        def replace_credentials():
            """在模拟元仓返回前保存新的账号凭据。"""
            update_connection(connection_id=self.connection.pk, app_key="new-key", app_secret="new-secret")
            return [WAREHOUSE]

        self.upstream.side_effect = replace_credentials
        response = self.bind()
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json()["errors"]["code"], "connection_changed")
        self.assertFalse(OverseasWarehouseBinding.objects.exists())

    def test_viewer_cannot_bind_or_read_and_disabled_connection_cannot_bind(self):
        """只读账号没有绑定管理权限，停用连接则保留历史绑定供管理员查看。"""
        self.assertEqual(self.bind().status_code, 201)
        self.upstream.reset_mock()
        viewer = User.objects.create(username="binding-viewer", status=User.Status.ACTIVE)
        self.authenticate(viewer)
        self.assertEqual(self.client.get(self.url).status_code, 403)
        self.assertEqual(self.bind().status_code, 403)
        root = User.objects.create(username="binding-root", is_root=True, status=User.Status.ACTIVE)
        self.authenticate(root)
        update_connection(connection_id=self.connection.pk, is_active=False)
        self.assertEqual(self.client.get(self.url).json()["data"]["count"], 1)
        self.assertEqual(self.bind().json()["errors"]["code"], "connection_inactive")
        self.upstream.assert_not_called()

    def test_binding_rolls_back_when_success_audit_fails(self):
        """成功日志写不进去时，避免留下没有操作记录的绑定。"""
        with patch(
            "apps.overseas_warehouse.services.warehouse_binding_service.create_operation_log",
            side_effect=RuntimeError(APP_SECRET),
        ), self.assertLogs("apps.overseas_warehouse", level="ERROR") as logs:
            response = self.bind()
        self.assertEqual(response.status_code, 500)
        self.assertEqual(response.json()["errors"]["code"], "warehouse_binding_failed")
        self.assertFalse(OverseasWarehouseBinding.objects.exists())
        self.assertNotIn(APP_SECRET, json.dumps([response.json(), logs.output]))
