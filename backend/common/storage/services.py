"""
-*- coding: utf-8 -*-
@File  : services.py
@Author: 61ackPink
@Time  : 2026/11/17
@Desc  : 公共文件存储操作
"""

import logging


logger = logging.getLogger(__name__)


def delete_storage_object_safely(storage, object_name):
    """尽力删除文件，失败时记录日志并返回 False。"""
    if not object_name:
        return True

    try:
        storage.delete(object_name)
    except Exception:
        logger.exception(
            "文件删除失败，storage=%s，object_name=%s",
            storage.__class__.__name__,
            object_name,
        )
        return False

    return True
