"""
-*- coding: utf-8 -*-
@File  : image_asset_service.py
@Author: 61ackPink
@Time  : 2026/11/17
@Desc  : 图片资源上传和删除服务
"""

from django.db import transaction
from django.db.models.deletion import ProtectedError

from apps.assets.exceptions import ImageAssetManageError
from apps.assets.models import ImageAsset
from apps.audit.services import create_operation_log
from common.storage import delete_storage_object_safely


def create_image_asset(
    *,
    uploaded_file,
    original_filename,
    image_format,
    mime_type,
    file_size,
    width,
    height,
    operator,
    audit_context=None,
):
    """上传图片并创建可以长期管理的资源记录。"""
    image_asset = ImageAsset(
        file=uploaded_file,
        original_filename=original_filename,
        image_format=image_format,
        mime_type=mime_type,
        file_size=file_size,
        width=width,
        height=height,
        uploaded_by=operator,
    )

    try:
        with transaction.atomic():
            # ImageField 保存时会先把文件写入存储，再插入数据库记录。
            # 如果后面的数据库或日志写入失败，下面的异常处理会清理新文件。
            image_asset.full_clean()
            image_asset.save()

            create_operation_log(
                operator=operator,
                module="assets",
                action="assets.upload",
                action_name="上传图片资源",
                summary=(
                    f"上传图片资源 {image_asset.original_filename}。"
                ),
                target_type="image_asset",
                target_id=image_asset.pk,
                target_name=image_asset.original_filename,
                changes={
                    "image_format": image_asset.image_format,
                    "file_size": image_asset.file_size,
                    "width": image_asset.width,
                    "height": image_asset.height,
                },
                audit_context=audit_context,
            )
    except Exception:
        # 对象存储不参与数据库事务。数据库回滚时，需要主动删除已经上传的文件。
        if image_asset.file and image_asset.file.name:
            delete_storage_object_safely(
                image_asset.file.storage,
                image_asset.file.name,
            )

        raise

    return image_asset


@transaction.atomic
def delete_image_asset(
    *,
    image_asset_id,
    operator,
    audit_context=None,
):
    """删除没有被其他业务引用的图片资源。"""
    try:
        # select_for_update 防止两个删除请求同时处理同一条资源记录。
        image_asset = ImageAsset.objects.select_for_update().get(
            pk=image_asset_id,
        )
    except ImageAsset.DoesNotExist as exc:
        raise ImageAssetManageError(
            "图片资源不存在。",
            code="image_asset_not_found",
        ) from exc

    # 删除后数据库记录已经不存在，所以要提前准备审计日志使用的快照。
    image_asset_snapshot = {
        "id": image_asset.pk,
        "original_filename": image_asset.original_filename,
        "image_format": image_asset.image_format,
        "file_size": image_asset.file_size,
        "width": image_asset.width,
        "height": image_asset.height,
    }
    # 在删除模型前保存对象键和存储实例，事务提交后还要用它们清理实际文件。
    object_name = image_asset.file.name
    storage = image_asset.file.storage

    try:
        # 未来商品图片使用 PROTECT 关联资源。即使上层漏查引用，数据库也会兜底。
        image_asset.delete()
    except ProtectedError as exc:
        raise ImageAssetManageError(
            "图片正在被业务数据使用，不能删除。",
            code="asset_in_use",
        ) from exc

    create_operation_log(
        operator=operator,
        module="assets",
        action="assets.delete",
        action_name="删除图片资源",
        summary=(
            "删除图片资源 "
            f"{image_asset_snapshot['original_filename']}。"
        ),
        target_type="image_asset",
        target_id=image_asset_snapshot["id"],
        target_name=image_asset_snapshot["original_filename"],
        changes={
            "image_asset": {
                "before": image_asset_snapshot,
            },
        },
        audit_context=audit_context,
    )

    # 先提交数据库删除和审计日志，再清理对象存储。
    # 这样数据库事务如果失败，图片仍然存在，不会留下失效引用。
    transaction.on_commit(
        lambda: delete_storage_object_safely(
            storage,
            object_name,
        )
    )
