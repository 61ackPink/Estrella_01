"""
-*- coding: utf-8 -*-
@File  : test_02_image_asset_service.py
@Author: 61ackPink
@Time  : 2026/11/17
@Desc  : 图片资源上传和删除服务测试
"""

from io import BytesIO
from unittest.mock import patch

from django.core.files.uploadedfile import SimpleUploadedFile
from django.db.models.deletion import ProtectedError
from django.test import TestCase
from PIL import Image

from apps.assets.exceptions import ImageAssetManageError
from apps.assets.models import ImageAsset
from apps.assets.services import (
    create_image_asset,
    delete_image_asset,
)
from apps.audit.models import OperationLog
from apps.users.models import User
from common.storage import PendingStorageDeletion


def build_test_image(name="product.png"):
    """生成一张不依赖磁盘的 PNG 测试图片。"""
    content = BytesIO()
    Image.new("RGB", (40, 30), color="white").save(
        content,
        format="PNG",
    )

    return SimpleUploadedFile(
        name,
        content.getvalue(),
        content_type="image/png",
    )


class ImageAssetServiceTests(TestCase):
    """图片对象存储和数据库事务需要一起保持完整。"""

    def setUp(self):
        """准备操作人。"""
        self.operator = User.objects.create(
            username="AssetServiceRoot",
            nickname="资源服务测试",
            status=User.Status.ACTIVE,
            is_root=True,
        )

    def create_asset(self):
        """通过正式服务创建测试资源。"""
        uploaded_file = build_test_image()

        return create_image_asset(
            uploaded_file=uploaded_file,
            original_filename=uploaded_file.name,
            image_format=ImageAsset.Format.PNG,
            mime_type="image/png",
            file_size=uploaded_file.size,
            width=40,
            height=30,
            operator=self.operator,
            audit_context={},
        )

    def test_create_asset_saves_object_record_and_audit_log(self):
        """上传成功后同时存在对象、数据库记录和审计日志。"""
        image_asset = self.create_asset()

        self.assertTrue(
            image_asset.file.storage.exists(
                image_asset.file.name,
            )
        )
        self.assertTrue(
            ImageAsset.objects.filter(pk=image_asset.pk).exists()
        )

        operation_log = OperationLog.objects.get(
            action="assets.upload",
        )
        self.assertEqual(
            operation_log.target_id,
            str(image_asset.pk),
        )
        self.assertEqual(
            operation_log.changes["image_format"],
            ImageAsset.Format.PNG,
        )

    @patch(
        "apps.assets.services.image_asset_service."
        "create_operation_log",
        side_effect=RuntimeError("日志写入失败"),
    )
    def test_create_failure_removes_new_storage_object(
        self,
        mocked_create_log,
    ):
        """数据库事务失败时不能把新文件遗留在存储中。"""
        uploaded_file = build_test_image()

        with self.assertRaises(RuntimeError):
            create_image_asset(
                uploaded_file=uploaded_file,
                original_filename=uploaded_file.name,
                image_format=ImageAsset.Format.PNG,
                mime_type="image/png",
                file_size=uploaded_file.size,
                width=40,
                height=30,
                operator=self.operator,
                audit_context={},
            )

        self.assertFalse(ImageAsset.objects.exists())
        mocked_create_log.assert_called_once()

    def test_delete_asset_removes_record_then_storage_object(self):
        """事务提交后才清理实际图片文件。"""
        image_asset = self.create_asset()
        object_name = image_asset.file.name
        storage = image_asset.file.storage

        with self.captureOnCommitCallbacks(execute=True):
            delete_image_asset(
                image_asset_id=image_asset.pk,
                operator=self.operator,
                audit_context={},
            )

        self.assertFalse(
            ImageAsset.objects.filter(pk=image_asset.pk).exists()
        )
        self.assertFalse(storage.exists(object_name))
        self.assertTrue(
            OperationLog.objects.filter(
                action="assets.delete",
                target_id=str(image_asset.pk),
            ).exists()
        )

    def test_delete_failure_keeps_object_location_after_record_deleted(self):
        """数据库记录删除后，存储失败任务仍应保留稳定对象定位。"""
        image_asset = self.create_asset()
        image_asset_id = image_asset.pk
        object_name = image_asset.file.name
        storage = image_asset.file.storage

        with patch.object(
            storage,
            "delete",
            side_effect=OSError("storage unavailable"),
        ):
            with self.assertLogs(
                "common.storage.services",
                level="ERROR",
            ):
                with self.captureOnCommitCallbacks(execute=True):
                    delete_image_asset(
                        image_asset_id=image_asset_id,
                        operator=self.operator,
                        audit_context={},
                    )

        self.assertFalse(
            ImageAsset.objects.filter(pk=image_asset_id).exists()
        )
        pending_deletion = PendingStorageDeletion.objects.get()
        self.assertEqual(pending_deletion.storage_alias, "public_media")
        self.assertEqual(pending_deletion.object_name, object_name)

    @patch(
        "apps.assets.models.ImageAsset.delete",
        side_effect=ProtectedError("资源正在使用", []),
    )
    def test_delete_protected_asset_returns_stable_error(
        self,
        mocked_delete,
    ):
        """未来被商品引用的图片会被数据库删除保护兜底。"""
        image_asset = self.create_asset()

        with self.assertRaises(ImageAssetManageError) as context:
            delete_image_asset(
                image_asset_id=image_asset.pk,
                operator=self.operator,
                audit_context={},
            )

        self.assertEqual(context.exception.code, "asset_in_use")
        self.assertTrue(
            ImageAsset.objects.filter(pk=image_asset.pk).exists()
        )
        mocked_delete.assert_called_once()
