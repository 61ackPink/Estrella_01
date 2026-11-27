"""
-*- coding: utf-8 -*-
@File  : test_03_image_asset_api.py
@Author: 61ackPink
@Time  : 2026/11/23
@Desc  : 图片资源接口和权限测试
"""

from io import BytesIO
from unittest.mock import patch

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from PIL import Image
from rest_framework import status
from rest_framework.test import APIClient

from apps.assets.exceptions import ImageAssetManageError
from apps.assets.models import ImageAsset
from apps.audit.models import OperationLog
from apps.rbac.models import Role
from apps.users.models import User


def build_uploaded_image(
    *,
    name="product.jpg",
    image_format="PNG",
    size=(64, 48),
):
    """生成指定格式和尺寸的接口测试图片。"""
    content = BytesIO()
    image_mode = "RGB"
    Image.new(image_mode, size, color="white").save(
        content,
        format=image_format,
    )

    return SimpleUploadedFile(
        name,
        content.getvalue(),
        content_type="application/octet-stream",
    )


class ImageAssetApiTests(TestCase):
    """图片资源接口返回、查询和权限边界测试。"""

    def setUp(self):
        """准备根管理员客户端。"""
        self.client = APIClient()
        self.root_user = User.objects.create(
            username="AssetApiRoot",
            nickname="资源接口测试",
            status=User.Status.ACTIVE,
            is_root=True,
        )
        self.client.force_authenticate(self.root_user)

    def upload_image(self, **kwargs):
        """通过正式上传接口创建图片。"""
        return self.client.post(
            "/api/assets/images/",
            {"file": build_uploaded_image(**kwargs)},
            format="multipart",
        )

    def test_upload_uses_real_format_and_normalizes_suffix(self):
        """扩展名和请求 MIME 不可信，以真实图片内容为准。"""
        response = self.upload_image(
            name="商品主图.jpg",
            image_format="PNG",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_201_CREATED,
        )
        image_asset = ImageAsset.objects.get()
        self.assertEqual(
            image_asset.original_filename,
            "商品主图.jpg",
        )
        self.assertEqual(
            image_asset.image_format,
            ImageAsset.Format.PNG,
        )
        self.assertTrue(image_asset.file.name.endswith(".png"))
        self.assertTrue(image_asset.thumbnail.name.endswith(".webp"))
        self.assertNotIn("商品主图", image_asset.file.name)
        self.assertEqual(response.data["width"], 64)
        self.assertEqual(response.data["height"], 48)
        self.assertTrue(response.data["url"])
        self.assertTrue(response.data["thumbnail_url"])
        self.assertNotEqual(
            response.data["url"],
            response.data["thumbnail_url"],
        )

    def test_list_supports_keyword_format_and_uploader_filters(self):
        """资源列表可以通过一个接口完成常用查询。"""
        self.upload_image(name="白色杯子.png")
        self.upload_image(
            name="黑色杯子.jpeg",
            image_format="JPEG",
        )

        response = self.client.get(
            "/api/assets/images/",
            {
                "keyword": "黑色",
                "image_format": "jpeg",
                "uploaded_by_id": self.root_user.pk,
            },
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["count"], 1)
        self.assertEqual(
            response.data["results"][0]["original_filename"],
            "黑色杯子.jpeg",
        )

    def test_list_filters_images_by_uploader_presence(self):
        """可以分别查询仍有上传人和上传人为空的图片。"""
        upload_response = self.upload_image(
            name="有关联上传人.jpg",
        )
        detached_asset = ImageAsset.objects.create(
            file="assets/images/tests/no-uploader.jpg",
            original_filename="无关联上传人.jpg",
            image_format=ImageAsset.Format.JPEG,
            mime_type="image/jpeg",
            file_size=1024,
            width=100,
            height=100,
            uploaded_by=None,
        )

        with_uploader_response = self.client.get(
            "/api/assets/images/",
            {"has_uploader": "true"},
        )
        without_uploader_response = self.client.get(
            "/api/assets/images/",
            {"has_uploader": "false"},
        )

        self.assertEqual(
            with_uploader_response.status_code,
            status.HTTP_200_OK,
        )
        self.assertEqual(with_uploader_response.data["count"], 1)
        self.assertEqual(
            with_uploader_response.data["results"][0]["id"],
            upload_response.data["id"],
        )
        self.assertEqual(
            without_uploader_response.status_code,
            status.HTTP_200_OK,
        )
        self.assertEqual(without_uploader_response.data["count"], 1)
        self.assertEqual(
            without_uploader_response.data["results"][0]["id"],
            detached_asset.pk,
        )
        self.assertIsNone(
            without_uploader_response.data["results"][0][
                "thumbnail_url"
            ]
        )

    def test_uploader_id_conflicts_with_missing_uploader_filter(self):
        """不能同时指定上传人 ID 并要求上传人为空。"""
        response = self.client.get(
            "/api/assets/images/",
            {
                "uploaded_by_id": self.root_user.pk,
                "has_uploader": "false",
            },
        )
        payload = response.json()

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )
        self.assertEqual(payload["message"], "请求数据校验失败。")
        self.assertEqual(
            payload["errors"]["has_uploader"][0],
            "指定上传人时，不能同时筛选无上传人的图片。",
        )

    def test_detail_returns_public_url_and_metadata(self):
        """详情返回访问地址，不向前端暴露存储凭证。"""
        upload_response = self.upload_image()
        image_asset_id = upload_response.data["id"]
        image_asset = ImageAsset.objects.get(pk=image_asset_id)

        response = self.client.get(
            f"/api/assets/images/{image_asset_id}/",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertTrue(response.data["url"])
        self.assertTrue(response.data["thumbnail_url"])
        self.assertEqual(
            response.data["file_size"],
            image_asset.file_size,
        )
        self.assertNotIn("access_key", response.data)
        self.assertNotIn("secret", response.data)

    @patch(
        "apps.assets.services.image_asset_service."
        "generate_image_asset_thumbnail",
        side_effect=ImageAssetManageError(
            "图片缩略图生成失败。",
            code="image_thumbnail_generation_failed",
        ),
    )
    def test_thumbnail_failure_returns_stable_error_without_record(
        self,
        _mocked_thumbnail,
    ):
        """缩略图失败时不保存图片记录并返回稳定错误码。"""
        response = self.upload_image()

        self.assertEqual(
            response.status_code,
            status.HTTP_500_INTERNAL_SERVER_ERROR,
        )
        self.assertEqual(
            response.data["code"],
            "image_thumbnail_generation_failed",
        )
        self.assertFalse(ImageAsset.objects.exists())

    @patch(
        "apps.assets.services.image_asset_service.create_operation_log",
        side_effect=RuntimeError("audit unavailable"),
    )
    def test_internal_upload_failure_returns_safe_error(
        self,
        _mocked_log,
    ):
        """存储后续内部失败不泄露异常并使用统一上传错误码。"""
        response = self.upload_image()

        self.assertEqual(
            response.status_code,
            status.HTTP_500_INTERNAL_SERVER_ERROR,
        )
        self.assertEqual(
            response.data["code"],
            "image_asset_upload_failed",
        )
        self.assertNotIn("audit unavailable", str(response.data))
        self.assertFalse(ImageAsset.objects.exists())

    def test_delete_removes_database_record_and_object(self):
        """删除成功后数据库记录和存储对象都不存在。"""
        upload_response = self.upload_image()
        image_asset = ImageAsset.objects.get(
            pk=upload_response.data["id"],
        )
        object_name = image_asset.file.name
        thumbnail_name = image_asset.thumbnail.name
        storage = image_asset.file.storage

        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.delete(
                f"/api/assets/images/{image_asset.pk}/",
            )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertFalse(
            ImageAsset.objects.filter(pk=image_asset.pk).exists()
        )
        self.assertFalse(storage.exists(object_name))
        self.assertFalse(storage.exists(thumbnail_name))

    @patch(
        "apps.assets.api.views.image_asset.delete_image_asset",
        side_effect=ImageAssetManageError(
            "图片资源不存在。",
            code="image_asset_not_found",
        ),
    )
    def test_concurrent_delete_missing_row_returns_not_found(
        self,
        mocked_delete_image_asset,
    ):
        """首次查询后被其他请求删除的图片也应返回 404。"""
        upload_response = self.upload_image(
            name="并发删除测试.png",
        )
        image_asset_id = upload_response.data["id"]

        # 模拟并发窗口：视图能够查到图片，但服务层加锁时记录已经被
        # 另一个请求删除。这里专门验证异常到 HTTP 状态码的映射。
        response = self.client.delete(
            f"/api/assets/images/{image_asset_id}/",
        )
        payload = response.json()

        self.assertEqual(
            response.status_code,
            status.HTTP_404_NOT_FOUND,
        )
        self.assertEqual(payload["code"], status.HTTP_404_NOT_FOUND)
        self.assertEqual(payload["message"], "请求的资源不存在。")
        self.assertEqual(
            payload["errors"]["detail"],
            "图片资源不存在。",
        )
        mocked_delete_image_asset.assert_called_once_with(
            image_asset_id=image_asset_id,
            operator=self.root_user,
            audit_context={
                "ip_address": "127.0.0.1",
                "request_method": "DELETE",
                "request_path": (
                    f"/api/assets/images/{image_asset_id}/"
                ),
                "request_id": "",
                "batch_id": None,
            },
        )

    def test_gif_is_rejected_by_business_rules(self):
        """有效 GIF 也不属于允许的业务图片格式。"""
        response = self.upload_image(
            name="animation.gif",
            image_format="GIF",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )
        self.assertEqual(
            response.json()["errors"]["file"][0],
            "图片只支持 JPG、PNG 和 WebP 格式。",
        )

    def test_webp_can_be_uploaded(self):
        """WebP 属于商品图片允许格式。"""
        response = self.upload_image(
            name="商品图.webp",
            image_format="WEBP",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_201_CREATED,
        )
        image_asset = ImageAsset.objects.get()
        self.assertEqual(
            image_asset.image_format,
            ImageAsset.Format.WEBP,
        )
        self.assertTrue(image_asset.file.name.endswith(".webp"))

    def test_file_larger_than_ten_mb_is_rejected(self):
        """即使内容能解码，超过 10 MB 也不能上传。"""
        oversized_image = build_uploaded_image(name="large.png")
        oversized_image = SimpleUploadedFile(
            oversized_image.name,
            oversized_image.read() + b"0" * (10 * 1024 * 1024),
            content_type="image/png",
        )

        response = self.client.post(
            "/api/assets/images/",
            {"file": oversized_image},
            format="multipart",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )
        self.assertEqual(
            response.json()["errors"]["file"][0],
            "图片不能超过 10 MB。",
        )

    def test_fake_image_is_rejected(self):
        """改成图片扩展名的普通文本不能通过校验。"""
        fake_image = SimpleUploadedFile(
            "fake.jpg",
            b"this is not an image",
            content_type="image/jpeg",
        )

        response = self.client.post(
            "/api/assets/images/",
            {"file": fake_image},
            format="multipart",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )
        self.assertFalse(ImageAsset.objects.exists())

    def test_excessive_dimensions_are_rejected(self):
        """图片长宽不能超过商品图片限制。"""
        response = self.upload_image(size=(8001, 1))

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )
        self.assertEqual(
            response.json()["errors"]["file"][0],
            "图片尺寸不能超过 8000 × 8000。",
        )

    def test_unauthenticated_request_is_rejected(self):
        """图片资源不能匿名查看。"""
        anonymous_client = APIClient()

        response = anonymous_client.get("/api/assets/images/")

        self.assertEqual(
            response.status_code,
            status.HTTP_401_UNAUTHORIZED,
        )

    def test_upload_permission_denial_is_audited(self):
        """高风险上传被权限系统拒绝时写入失败日志。"""
        empty_role = Role.objects.create(
            name="无资源权限角色",
            code="no_asset_permission",
        )
        ordinary_user = User.objects.create(
            username="NoAssetPermission",
            nickname="无权限用户",
            status=User.Status.ACTIVE,
            role=empty_role,
        )
        self.client.force_authenticate(ordinary_user)

        response = self.upload_image()

        self.assertEqual(
            response.status_code,
            status.HTTP_403_FORBIDDEN,
        )
        operation_log = OperationLog.objects.get(
            action="assets.upload",
            result=OperationLog.Result.FAILED,
        )
        self.assertEqual(
            operation_log.failure_code,
            "rbac_permission_denied",
        )
        self.assertEqual(
            operation_log.target_type,
            "image_asset",
        )
