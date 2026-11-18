"""
-*- coding: utf-8 -*-
@File  : user_service.py
@Author: 61ackPink
@Time  : 2026/10/22
@Desc  : 用户业务服务
"""

from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction

from apps.audit.services import create_operation_log
from apps.users.models import User
from common.database import is_unique_constraint_violation
from common.storage import (
    PUBLIC_MEDIA_STORAGE_ALIAS,
    delete_storage_object_safely,
)


@transaction.atomic
def create_user(*, username, password, nickname=None, email=None):
    """
    创建普通用户。

    公开注册不能指定角色、账号状态或根管理员身份。
    """
    username = username.strip()
    nickname = nickname.strip() if nickname else ""
    if not nickname:
        nickname = username
    email = email.strip().lower() if email else None

    user = User(
        username=username,
        nickname=nickname,
        email=email,
    )

    validate_password(password, user=user)

    user.set_password(password)
    user.full_clean()
    _save_user(user)

    return user


def update_user_profile(
    *,
    user,
    audit_context=None,
    **data,
):
    """
    修改用户自己的资料。

    数据库和操作日志由原子事务一同回滚。头像存储不受数据库事务控制，
    因此只补偿删除本次从未提交状态实际写入的新头像；旧头像仍在事务
    提交后删除。补偿删除失败不会覆盖触发回滚的原始异常。
    """
    update_fields = []
    old_nickname = user.nickname
    old_email = user.email
    old_avatar_name = user.avatar.name if user.avatar else ""

    for field, value in data.items():
        if field == "avatar":
            avatar_changed = (
                value is not None
                or bool(old_avatar_name)
            )

            if not avatar_changed:
                continue
        elif getattr(user, field) == value:
            continue

        setattr(user, field, value)
        update_fields.append(field)

    if not update_fields:
        return user

    # 新上传文件在模型保存前处于未提交状态。保留这个具体 FieldFile
    # 实例，异常时只有它已经转为已提交，才能证明本次调用实际写入过对象。
    pending_avatar_file = None
    if "avatar" in update_fields and user.avatar:
        avatar_file = user.avatar
        if not avatar_file._committed:
            pending_avatar_file = avatar_file

    update_fields.append("updated_at")

    try:
        with transaction.atomic():
            _save_user(user, update_fields=update_fields)

            new_avatar_name = user.avatar.name if user.avatar else ""
            changes = {}
            if "nickname" in update_fields:
                changes["nickname"] = {
                    "before": old_nickname,
                    "after": user.nickname,
                }

            if "email" in update_fields:
                changes["email"] = {
                    "before": old_email,
                    "after": user.email,
                }

            if "avatar" in update_fields:
                if old_avatar_name and new_avatar_name:
                    avatar_operation = "replaced"
                elif new_avatar_name:
                    avatar_operation = "uploaded"
                else:
                    avatar_operation = "cleared"

                changes["avatar"] = {
                    "before": bool(old_avatar_name),
                    "after": bool(new_avatar_name),
                    "operation": avatar_operation,
                }

            create_operation_log(
                operator=user,
                module="users",
                action="users.profile_update",
                action_name="修改个人资料",
                target_type="user",
                target_id=user.pk,
                target_name=user.username,
                changes=changes,
                audit_context=audit_context,
            )

            # 更换或清空头像后，只在包含业务和日志写入的事务提交后删除旧对象。
            if (
                "avatar" in data
                and old_avatar_name
                and old_avatar_name != new_avatar_name
            ):
                transaction.on_commit(
                    lambda: delete_storage_object_safely(
                        PUBLIC_MEDIA_STORAGE_ALIAS,
                        old_avatar_name,
                    )
                )
    except Exception:
        # 先退出本服务的原子块，再清理新对象和登记失败任务，避免补偿记录
        # 跟随本服务事务一同回滚。调用方额外包裹外层事务时仍应让异常传播。
        if (
            pending_avatar_file is not None
            and pending_avatar_file._committed
            and pending_avatar_file.name
            and pending_avatar_file.name != old_avatar_name
        ):
            delete_storage_object_safely(
                PUBLIC_MEDIA_STORAGE_ALIAS,
                pending_avatar_file.name,
            )

        raise

    return user


def _save_user(user, **save_kwargs):
    """保存用户，并把已确认字段的并发唯一冲突转为字段错误。"""
    try:
        with transaction.atomic():
            user.save(**save_kwargs)
    except IntegrityError as exc:
        if not is_unique_constraint_violation(exc):
            raise

        conflicts = User.objects.exclude(pk=user.pk)
        if conflicts.filter(username__iexact=user.username).exists():
            raise ValidationError(
                {"username": "这个用户名已经被使用。"}
            ) from exc

        if (
            user.email
            and conflicts.filter(email__iexact=user.email).exists()
        ):
            raise ValidationError(
                {"email": "这个邮箱已经被使用。"}
            ) from exc

        raise
