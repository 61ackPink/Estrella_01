"""
-*- coding: utf-8 -*-
@File  : test_04_image_asset_audit.py
@Author: 61ackPink
@Time  : 2026/11/17
@Desc  : 图片资源操作日志展示测试
"""

from django.test import TestCase

from apps.audit.models import OperationLog
from apps.audit.services import (
    build_operation_log_presentation,
    get_operation_log_module_name,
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
