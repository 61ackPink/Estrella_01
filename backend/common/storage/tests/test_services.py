"""
-*- coding: utf-8 -*-
@File  : test_services.py
@Author: 61ackPink
@Time  : 2026/11/17
@Desc  : 公共文件操作测试
"""

from unittest.mock import Mock

from django.test import SimpleTestCase

from common.storage import delete_storage_object_safely


class StorageServiceTests(SimpleTestCase):
    """文件删除失败补偿规则。"""

    def test_delete_success_returns_true(self):
        """存储删除成功时返回 True。"""
        storage = Mock()

        result = delete_storage_object_safely(
            storage,
            "users/avatars/test.png",
        )

        self.assertTrue(result)
        storage.delete.assert_called_once_with(
            "users/avatars/test.png"
        )

    def test_delete_failure_is_logged_and_returns_false(self):
        """清理失败不能抛出异常覆盖主业务结果。"""
        storage = Mock()
        storage.delete.side_effect = RuntimeError("storage failed")

        with self.assertLogs(
            "common.storage.services",
            level="ERROR",
        ):
            result = delete_storage_object_safely(
                storage,
                "users/avatars/test.png",
            )

        self.assertFalse(result)
