"""
-*- coding: utf-8 -*-
@File  : test_configuration_api.py
@Author: 61ackPink
@Time  : 2026/11/27
@Desc  : 海外仓服务商与站点接口测试
"""

from unittest.mock import patch

from django.contrib.auth import get_user_model
from rest_framework.test import APIClient, APITestCase

from apps.audit.models import OperationLog
from apps.overseas_warehouse.models import InventoryProvider, InventorySite
from apps.rbac.models import Page, Permission, Role


class InventoryConfigurationApiTests(APITestCase):
    providers_url = "/api/inventory/providers/"
    sites_url = "/api/inventory/sites/"

    def setUp(self):
        user_model = get_user_model()
        self.user = user_model.objects.create(
            username="inventory_operator", status=user_model.Status.ACTIVE,
        )
        self.role = Role.objects.create(code="inventory_operator", name="库存管理员")
        self.user.role = self.role
        self.user.save(update_fields=["role"])
        self.page = Page.objects.create(code="inventory_settings", name="库存设置")
        self.role.pages.add(self.page)
        self.view_permission = Permission.objects.create(
            code="inventory_settings.view", name="查看库存设置", page=self.page,
        )
        self.manage_permission = Permission.objects.create(
            code="inventory.manage_providers", name="管理服务商和站点", page=self.page,
        )
        self.role.permissions.add(self.view_permission, self.manage_permission)
        self.client.force_authenticate(self.user)

    def create_provider(self, code="provider_a"):
        return self.client.post(self.providers_url, {"code": code, "name": "服务商"}, format="json")

    def create_site(self, provider_id, **overrides):
        return self.client.post(self.sites_url, {
            "provider_id": provider_id, "code": "th", "name": "泰国站", "country_code": "TH",
            **overrides,
        }, format="json")

    def test_provider_create_read_and_disable(self):
        response = self.create_provider()
        self.assertEqual(response.status_code, 201)
        provider = response.json()["data"]
        self.assertTrue(provider["is_active"])
        url = f"{self.providers_url}{provider['id']}/"
        self.assertEqual(self.client.get(url).json()["data"], provider)

        response = self.client.patch(url, {"is_active": False}, format="json")
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.json()["data"]["is_active"])
        listed = self.client.get(self.providers_url, {"keyword": "provider", "is_active": "false"})
        self.assertEqual(listed.json()["data"]["count"], 1)
        log = OperationLog.objects.get(action="inventory_providers.update")
        self.assertEqual(log.target_id, str(provider["id"]))
        self.assertEqual(log.changes, {"is_active": {"before": True, "after": False}})
        self.assertTrue(log.summary)

    def test_site_create_read_filter_and_patch(self):
        first = self.create_provider().json()["data"]["id"]
        second = self.create_provider("provider_b").json()["data"]["id"]
        response = self.create_site(first)
        self.assertEqual(response.status_code, 201)
        site = response.json()["data"]
        self.assertEqual(site["provider_id"], first)
        self.assertEqual(self.create_site(second).status_code, 201)
        url = f"{self.sites_url}{site['id']}/"
        self.assertEqual(self.client.get(url).json()["data"], site)
        response = self.client.patch(url, {"country_code": "VN", "name": "越南站"}, format="json")
        self.assertEqual(response.status_code, 200)
        listed = self.client.get(self.sites_url, {
            "provider_id": first, "country_code": "VN", "keyword": "越南", "page_size": 1,
        }).json()["data"]
        self.assertEqual(listed["count"], 1)
        self.assertEqual(listed["results"][0]["id"], site["id"])
        log = OperationLog.objects.get(action="inventory_sites.update")
        self.assertEqual(log.target_type, "inventory_site")
        self.assertEqual(log.changes["country_code"], {"before": "TH", "after": "VN"})

    def test_rejects_duplicates_invalid_fields_and_missing_resource(self):
        provider_id = self.create_provider().json()["data"]["id"]
        response = self.create_provider()
        self.assertEqual(response.status_code, 400)
        self.assertIn("code", response.json()["errors"])
        site_id = self.create_site(provider_id).json()["data"]["id"]
        response = self.create_site(provider_id)
        self.assertEqual(response.status_code, 400)
        self.assertIn("code", response.json()["errors"])
        self.assertEqual(self.create_site(999999).status_code, 400)
        self.assertEqual(self.create_site(provider_id, country_code="th").status_code, 400)
        url = f"{self.sites_url}{site_id}/"
        for payload in ({}, {"name": "泰国站"}, {"code": "new"}, {"provider_id": provider_id}):
            with self.subTest(payload=payload):
                self.assertEqual(self.client.patch(url, payload, format="json").status_code, 400)
        self.assertEqual(self.client.patch(f"{self.sites_url}999999/", {"name": "缺失"}, format="json").status_code, 404)
        self.assertEqual(InventorySite.objects.count(), 1)
        self.assertFalse(OperationLog.objects.filter(action="inventory_sites.update").exists())

    def test_read_and_write_permissions_are_independent(self):
        provider = InventoryProvider.objects.create(code="provider_a", name="服务商")
        site = InventorySite.objects.create(
            provider=provider, code="th", name="泰国站", country_code="TH",
        )
        self.role.permissions.remove(self.manage_permission)
        self.assertEqual(self.client.get(self.providers_url).status_code, 200)
        self.assertEqual(self.create_provider("provider_b").status_code, 403)
        denied = self.client.patch(f"{self.sites_url}{site.pk}/", {"is_active": False}, format="json")
        self.assertEqual(denied.status_code, 403)
        self.assertTrue(OperationLog.objects.filter(
            result=OperationLog.Result.FAILED, action="inventory.manage_providers",
            target_type="inventory_site", target_id=str(site.pk),
        ).exists())
        self.role.permissions.set([self.manage_permission])
        self.assertEqual(self.client.get(self.sites_url).status_code, 403)
        self.assertEqual(self.create_provider("provider_b").status_code, 201)
        self.assertEqual(APIClient().get(self.providers_url).status_code, 401)

    def test_audit_failure_rolls_back_business_write(self):
        provider = InventoryProvider.objects.create(code="existing", name="原名称")
        with patch("apps.overseas_warehouse.services.configuration.create_operation_log", side_effect=RuntimeError):
            with self.assertRaises(RuntimeError):
                self.create_provider()
            with self.assertRaises(RuntimeError):
                self.client.patch(f"{self.providers_url}{provider.pk}/", {"name": "新名称"}, format="json")
        self.assertFalse(InventoryProvider.objects.filter(code="provider_a").exists())
        provider.refresh_from_db()
        self.assertEqual(provider.name, "原名称")
