"""
-*- coding: utf-8 -*-
@File  : test_05_image_asset_uploader_api.py
@Author: 61ackPink
@Time  : 2026/11/18
@Desc  : 图片上传人选项接口、搜索、分页和权限测试
"""

from django.test import TestCase
from rest_framework import status
from rest_framework.test import APIClient

from apps.assets.models import ImageAsset
from apps.audit.models import OperationLog
from apps.rbac.models import Permission, Role
from apps.users.models import User


class ImageAssetUploaderApiTests(TestCase):
    """图片上传人筛选选项的接口边界测试。"""

    url = "/api/assets/images/uploaders/"

    def setUp(self):
        """准备根管理员和测试资源编号。"""
        self.client = APIClient()
        self.root_user = User.objects.create(
            username="UploaderApiRoot",
            nickname="上传人接口测试",
            status=User.Status.ACTIVE,
            is_root=True,
        )
        self.client.force_authenticate(self.root_user)
        self.asset_sequence = 0

    def create_user(
        self,
        *,
        username,
        nickname,
        role=None,
    ):
        """创建用于上传人选项测试的用户。"""
        return User.objects.create(
            username=username,
            nickname=nickname,
            status=User.Status.ACTIVE,
            role=role,
        )

    def create_image_asset(self, *, uploaded_by):
        """创建不依赖真实存储文件的图片资源记录。"""
        self.asset_sequence += 1

        return ImageAsset.objects.create(
            file=(
                "assets/images/tests/"
                f"uploader-{self.asset_sequence}.jpg"
            ),
            original_filename=(
                f"上传人测试-{self.asset_sequence}.jpg"
            ),
            image_format=ImageAsset.Format.JPEG,
            mime_type="image/jpeg",
            file_size=1024,
            width=100,
            height=100,
            uploaded_by=uploaded_by,
        )

    def create_assets_viewer(self):
        """创建只有 assets.view 权限、没有 users.view 的用户。"""
        role = Role.objects.create(
            name="图片资源查看角色",
            code="asset_viewer",
        )
        assets_view = Permission.objects.create(
            name="查看图片资源",
            code="assets.view",
            is_system=True,
        )
        role.permissions.add(assets_view)

        return self.create_user(
            username="AssetViewer",
            nickname="图片查看员",
            role=role,
        )

    def test_list_returns_only_actual_uploaders_once(self):
        """只返回实际上传过图片的用户，同一上传人只出现一次。"""
        first_uploader = self.create_user(
            username="FirstUploader",
            nickname="甲上传人",
        )
        second_uploader = self.create_user(
            username="SecondUploader",
            nickname="乙上传人",
        )
        self.create_user(
            username="NoImageUser",
            nickname="没有图片",
        )

        # 同一个人上传多张图片，用于确认接口不会重复返回该用户。
        self.create_image_asset(uploaded_by=first_uploader)
        self.create_image_asset(uploaded_by=first_uploader)
        self.create_image_asset(uploaded_by=second_uploader)
        # 空上传人记录不应该伪造成一个用户选项。
        self.create_image_asset(uploaded_by=None)

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["count"], 2)
        self.assertSetEqual(
            {
                item["id"]
                for item in response.data["results"]
            },
            {
                first_uploader.pk,
                second_uploader.pk,
            },
        )
        self.assertEqual(
            set(response.data["results"][0]),
            {
                "id",
                "username",
                "nickname",
                "display_name",
            },
        )

    def test_display_name_falls_back_to_username(self):
        """历史空昵称用户使用用户名作为页面显示名称。"""
        uploader = self.create_user(
            username="LegacyUploader",
            nickname="",
        )
        self.create_image_asset(uploaded_by=uploader)

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(
            response.data["results"][0]["display_name"],
            "LegacyUploader",
        )

    def test_keyword_searches_username_and_nickname(self):
        """关键词可以分别命中用户名和昵称。"""
        username_uploader = self.create_user(
            username="CameraOperator",
            nickname="摄影人员",
        )
        nickname_uploader = self.create_user(
            username="ProductEditor",
            nickname="商品摄影师",
        )
        self.create_image_asset(uploaded_by=username_uploader)
        self.create_image_asset(uploaded_by=nickname_uploader)

        username_response = self.client.get(
            self.url,
            {"keyword": "Camera"},
        )
        nickname_response = self.client.get(
            self.url,
            {"keyword": "商品"},
        )

        self.assertEqual(username_response.data["count"], 1)
        self.assertEqual(
            username_response.data["results"][0]["id"],
            username_uploader.pk,
        )
        self.assertEqual(nickname_response.data["count"], 1)
        self.assertEqual(
            nickname_response.data["results"][0]["id"],
            nickname_uploader.pk,
        )

    def test_list_uses_standard_pagination(self):
        """上传人较多时使用项目统一分页结构。"""
        for index in range(3):
            uploader = self.create_user(
                username=f"PagedUploader{index}",
                nickname=f"分页上传人{index}",
            )
            self.create_image_asset(uploaded_by=uploader)

        response = self.client.get(
            self.url,
            {
                "page": 2,
                "page_size": 2,
            },
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["count"], 3)
        self.assertEqual(response.data["page"], 2)
        self.assertEqual(response.data["page_size"], 2)
        self.assertEqual(response.data["total_pages"], 2)
        self.assertEqual(len(response.data["results"]), 1)

    def test_keyword_longer_than_limit_uses_standard_error_response(self):
        """非法关键词由全局异常处理器返回统一错误结构。"""
        response = self.client.get(
            self.url,
            {"keyword": "a" * 101},
        )
        payload = response.json()

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )
        self.assertEqual(payload["code"], status.HTTP_400_BAD_REQUEST)
        self.assertEqual(payload["message"], "请求数据校验失败。")
        self.assertIsNone(payload["data"])
        self.assertIn("keyword", payload["errors"])

    def test_assets_view_permission_is_enough(self):
        """图片查看者不需要额外获得 users.view 权限。"""
        viewer = self.create_assets_viewer()
        uploader = self.create_user(
            username="VisibleUploader",
            nickname="可见上传人",
        )
        self.create_image_asset(uploaded_by=uploader)
        self.client.force_authenticate(viewer)

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["count"], 1)

    def test_user_without_assets_view_is_rejected(self):
        """登录用户没有 assets.view 时不能读取上传人选项。"""
        empty_role = Role.objects.create(
            name="无图片权限角色",
            code="no_asset_view",
        )
        user = self.create_user(
            username="NoAssetView",
            nickname="无图片权限用户",
            role=empty_role,
        )
        self.client.force_authenticate(user)

        response = self.client.get(self.url)

        self.assertEqual(
            response.status_code,
            status.HTTP_403_FORBIDDEN,
        )

    def test_unauthenticated_request_is_rejected(self):
        """匿名用户不能读取上传人选项。"""
        anonymous_client = APIClient()

        response = anonymous_client.get(self.url)

        self.assertEqual(
            response.status_code,
            status.HTTP_401_UNAUTHORIZED,
        )

    def test_reading_uploader_options_does_not_create_audit_log(self):
        """普通筛选读取不产生没有业务价值的操作日志。"""
        uploader = self.create_user(
            username="AuditUploader",
            nickname="日志测试上传人",
        )
        self.create_image_asset(uploaded_by=uploader)

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertFalse(OperationLog.objects.exists())
