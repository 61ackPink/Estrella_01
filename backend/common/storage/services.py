"""
-*- coding: utf-8 -*-
@File  : services.py
@Author: 61ackPink
@Time  : 2026/11/17
@Desc  : 公共文件存储操作与删除补偿
"""

import logging

from django.core.files.storage import storages
from django.db import connection
from django.db.models import F
from django.utils import timezone

from common.storage.models import PendingStorageDeletion


logger = logging.getLogger(__name__)


def _safe_delete_error(exc):
    """生成不包含供应商响应、地址或凭据的持久化错误。"""
    return f"{exc.__class__.__name__}: 文件删除失败。"


def _try_delete_storage_object(storage_alias, object_name):
    """尝试一次幂等删除，并返回结果和可安全持久化的错误。"""
    try:
        storage = storages[storage_alias]
        storage.delete(object_name)
    except FileNotFoundError:
        # 对象已经不存在也达到了清理目标。
        return True, ""
    except Exception as exc:
        logger.exception(
            "文件删除失败，storage_alias=%s，object_name=%s",
            storage_alias,
            object_name,
        )
        return False, _safe_delete_error(exc)

    return True, ""


def register_pending_storage_deletion(
    storage_alias,
    object_name,
    *,
    last_error,
):
    """按逻辑存储名和对象键幂等登记待清理记录。"""
    attempted_at = timezone.now()
    pending_deletion, _ = PendingStorageDeletion.objects.get_or_create(
        storage_alias=storage_alias,
        object_name=object_name,
    )
    PendingStorageDeletion.objects.filter(
        pk=pending_deletion.pk,
    ).update(
        attempt_count=F("attempt_count") + 1,
        last_error=last_error,
        last_attempt_at=attempted_at,
        updated_at=attempted_at,
    )
    pending_deletion.refresh_from_db()

    return pending_deletion


def delete_storage_object_safely(storage_alias, object_name):
    """
    尽力删除文件，失败时持久登记重试任务并返回 False。

    本函数不抛出删除或任务登记异常，避免覆盖已经提交的业务结果或触发
    回滚的原始异常。任务登记也失败时会留下包含逻辑存储名和对象键的
    CRITICAL 日志，运维人员可用管理命令直接重试该对象。
    """
    if not object_name:
        return True

    deleted, last_error = _try_delete_storage_object(
        storage_alias,
        object_name,
    )
    if deleted:
        return True

    try:
        register_pending_storage_deletion(
            storage_alias,
            object_name,
            last_error=last_error,
        )
        if connection.in_atomic_block:
            # Django 没有事务回滚回调。若调用方另外包裹外层事务，这条记录
            # 可能随外层回滚；保留稳定定位信息供直接重试命令兜底。
            logger.critical(
                "待清理任务已在未提交事务中登记，外层事务回滚时需直接重试，"
                "storage_alias=%s，object_name=%s",
                storage_alias,
                object_name,
            )
    except Exception:
        logger.critical(
            "文件删除失败且待清理任务登记失败，"
            "storage_alias=%s，object_name=%s",
            storage_alias,
            object_name,
            exc_info=True,
        )

    return False


def retry_pending_storage_deletion(pending_deletion):
    """重试一条待清理记录；成功后删除记录，失败时更新尝试信息。"""
    deleted, last_error = _try_delete_storage_object(
        pending_deletion.storage_alias,
        pending_deletion.object_name,
    )
    if deleted:
        pending_deletion.delete()
        return True

    register_pending_storage_deletion(
        pending_deletion.storage_alias,
        pending_deletion.object_name,
        last_error=last_error,
    )
    return False
