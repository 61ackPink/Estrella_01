"""
-*- coding: utf-8 -*-
@File  : test_04_image_asset_audit.py
@Author: 61ackPink
@Time  : 2026/11/17
@Desc  : 图片资源操作日志展示测试
"""

from io import BytesIO
from unittest.mock import patch
from uuid import uuid4

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from PIL import Image
from rest_framework import status
from rest_framework.test import APIClient

from apps.assets.exceptions import ImageAssetManageError
from apps.assets.models import ImageAsset
from apps.audit.models import OperationLog
from apps.audit.services import (
    build_operation_log_presentation,
    get_operation_log_module_name,
)
from apps.users.models import User


def build_audit_test_image(name="batch-image.png"):
    """生成批次审计接口测试使用的小图片。"""
    content = BytesIO()
    Image.new("RGB", (32, 32), color="white").save(
        content,
        format="PNG",
    )

    return SimpleUploadedFile(
        name,
        content.getvalue(),
        content_type="image/png",
    )


class ImageAssetAuditPresentationTests(TestCase):
    """图片资源日志可以被前端语义化展示。"""

    def test_image_asset_module_and_fields_have_chinese_labels(self):
        """日志模块和图片元数据不直接显示内部字段名。"""
        operation_log = OperationLog.objects.create(
            module="assets",
            action="assets.upload",
            action_name="上传图片资源",
            target_type="image_asset",
            target_id="1",
            target_name="商品图.jpg",
            summary="上传图片资源 商品图.jpg。",
            changes={
                "image_format": "jpeg",
                "file_size": 1024,
                "width": 800,
                "height": 800,
            },
        )

        presentation = build_operation_log_presentation(
            operation_log,
        )
        labels = {
            item["field"]: item["label"]
            for item in presentation["changes"]
        }

        self.assertEqual(
            get_operation_log_module_name(operation_log),
            "图片资源",
        )
        self.assertEqual(labels["image_format"], "图片格式")
        self.assertEqual(labels["file_size"], "文件大小")
        self.assertEqual(labels["width"], "图片宽度")
        self.assertEqual(labels["height"], "图片高度")


class ImageAssetBatchAuditTests(TestCase):
    """图片批量操作的每个请求都保留独立审计明细。"""

    def setUp(self):
        """准备根管理员和接口客户端。"""
        self.client = APIClient()
        self.root_user = User.objects.create(
            username="AssetBatchAuditRoot",
            nickname="图片批次审计测试",
            status=User.Status.ACTIVE,
            is_root=True,
        )
        self.client.force_authenticate(self.root_user)

    def create_image_asset(self, name="待删除图片.png"):
        """直接创建删除接口测试所需的图片资源记录。"""
        return ImageAsset.objects.create(
            file=f"assets/images/tests/{uuid4().hex}.png",
            original_filename=name,
            image_format=ImageAsset.Format.PNG,
            mime_type="image/png",
            file_size=1024,
            width=32,
            height=32,
            uploaded_by=self.root_user,
        )

    def test_successful_upload_saves_batch_id(self):
        """批量上传中的成功项应保存批次编号。"""
        batch_id = uuid4()

        response = self.client.post(
            "/api/assets/images/",
            {"file": build_audit_test_image()},
            format="multipart",
            HTTP_X_BATCH_ID=str(batch_id),
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        operation_log = OperationLog.objects.get(action="assets.upload")
        self.assertEqual(operation_log.batch_id, batch_id)
        self.assertEqual(operation_log.result, OperationLog.Result.SUCCESS)

    def test_failed_upload_validation_saves_batch_detail(self):
        """批量上传中的校验失败项应保留安全文件名和失败原因。"""
        batch_id = uuid4()
        invalid_file = SimpleUploadedFile(
            "伪造商品图.png",
            b"not-an-image",
            content_type="image/png",
        )

        response = self.client.post(
            "/api/assets/images/",
            {"file": invalid_file},
            format="multipart",
            HTTP_X_BATCH_ID=str(batch_id),
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        operation_log = OperationLog.objects.get(action="assets.upload")
        self.assertEqual(operation_log.batch_id, batch_id)
        self.assertEqual(operation_log.result, OperationLog.Result.FAILED)
        self.assertEqual(
            operation_log.failure_code,
            "image_validation_failed",
        )
        self.assertEqual(operation_log.target_name, "伪造商品图.png")
        self.assertEqual(operation_log.changes, {})

    def test_single_upload_validation_failure_keeps_audit_scope(self):
        """普通单项校验失败继续沿用原有规则，不额外写操作日志。"""
        invalid_file = SimpleUploadedFile(
            "普通伪造图片.png",
            b"not-an-image",
            content_type="image/png",
        )

        response = self.client.post(
            "/api/assets/images/",
            {"file": invalid_file},
            format="multipart",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertFalse(OperationLog.objects.exists())

    def test_successful_delete_saves_batch_id(self):
        """批量删除中的成功项应保存批次编号。"""
        batch_id = uuid4()
        image_asset = self.create_image_asset()

        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.delete(
                f"/api/assets/images/{image_asset.pk}/",
                HTTP_X_BATCH_ID=str(batch_id),
            )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        operation_log = OperationLog.objects.get(action="assets.delete")
        self.assertEqual(operation_log.batch_id, batch_id)
        self.assertEqual(operation_log.result, OperationLog.Result.SUCCESS)

    def test_missing_delete_target_saves_batch_failure(self):
        """批量删除中的 404 项应保存路由资源编号。"""
        batch_id = uuid4()

        response = self.client.delete(
            "/api/assets/images/999999/",
            HTTP_X_BATCH_ID=str(batch_id),
        )

        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
        operation_log = OperationLog.objects.get(action="assets.delete")
        self.assertEqual(operation_log.batch_id, batch_id)
        self.assertEqual(operation_log.result, OperationLog.Result.FAILED)
        self.assertEqual(
            operation_log.failure_code,
            "image_asset_not_found",
        )
        self.assertEqual(operation_log.target_id, "999999")

    def test_single_missing_delete_keeps_audit_scope(self):
        """普通单项删除 404 继续沿用原有规则，不额外写操作日志。"""
        response = self.client.delete(
            "/api/assets/images/999999/",
        )

        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
        self.assertFalse(OperationLog.objects.exists())

    @patch(
        "apps.assets.api.views.image_asset.delete_image_asset",
        side_effect=ImageAssetManageError(
            "图片资源不存在。",
            code="image_asset_not_found",
        ),
    )
    def test_concurrent_missing_delete_saves_batch_failure(
        self,
        mocked_delete_image_asset,
    ):
        """服务层竞争后发现图片不存在时也应保留批次 404 明细。"""
        batch_id = uuid4()
        image_asset = self.create_image_asset("并发删除图片.png")

        response = self.client.delete(
            f"/api/assets/images/{image_asset.pk}/",
            HTTP_X_BATCH_ID=str(batch_id),
        )

        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
        operation_log = OperationLog.objects.get(action="assets.delete")
        self.assertEqual(operation_log.batch_id, batch_id)
        self.assertEqual(operation_log.result, OperationLog.Result.FAILED)
        self.assertEqual(
            operation_log.failure_code,
            "image_asset_not_found",
        )
        self.assertEqual(operation_log.target_id, str(image_asset.pk))
        self.assertEqual(
            operation_log.target_name,
            "并发删除图片.png",
        )
        mocked_delete_image_asset.assert_called_once()

    @patch(
        "apps.assets.api.views.image_asset.delete_image_asset",
        side_effect=ImageAssetManageError(
            "图片正在被业务数据使用，不能删除。",
            code="asset_in_use",
        ),
    )
    def test_asset_in_use_failure_saves_batch_id(
        self,
        mocked_delete_image_asset,
    ):
        """批量删除中的引用冲突项应继续保留失败明细。"""
        batch_id = uuid4()
        image_asset = self.create_image_asset("被引用图片.png")

        response = self.client.delete(
            f"/api/assets/images/{image_asset.pk}/",
            HTTP_X_BATCH_ID=str(batch_id),
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        operation_log = OperationLog.objects.get(action="assets.delete")
        self.assertEqual(operation_log.batch_id, batch_id)
        self.assertEqual(operation_log.result, OperationLog.Result.FAILED)
        self.assertEqual(operation_log.failure_code, "asset_in_use")
        mocked_delete_image_asset.assert_called_once()

    def test_permission_denial_saves_batch_id(self):
        """批量请求中的 403 项应关联权限拒绝日志。"""
        batch_id = uuid4()
        ordinary_user = User.objects.create(
            username="BatchNoPermission",
            nickname="批次无权限用户",
            status=User.Status.ACTIVE,
        )
        self.client.force_authenticate(ordinary_user)

        response = self.client.post(
            "/api/assets/images/",
            {"file": build_audit_test_image()},
            format="multipart",
            HTTP_X_BATCH_ID=str(batch_id),
        )

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        operation_log = OperationLog.objects.get(action="assets.upload")
        self.assertEqual(operation_log.batch_id, batch_id)
        self.assertEqual(operation_log.module, "rbac")
        self.assertEqual(
            operation_log.failure_code,
            "rbac_permission_denied",
        )
