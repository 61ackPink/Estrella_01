"""
-*- coding: utf-8 -*-
@File  : user_service.py
@Author: 61ackPink
@Time  : 2026/10/22
@Desc  : 用户业务服务
"""

from django.contrib.auth.password_validation import validate_password
from django.db import transaction

from apps.audit.services import create_operation_log
from apps.users.models import User
from common.storage import delete_storage_object_safely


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
    user.save()

    return user


@transaction.atomic
def update_user_profile(
    *,
    user,
    audit_context=None,
    **data,
):
    """修改用户自己的资料。"""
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

    update_fields.append("updated_at")
    user.save(update_fields=update_fields)

    new_avatar_name = user.avatar.name if user.avatar else ""
    changes = {}
    changed_names = []

    if "nickname" in update_fields:
        changes["nickname"] = {
            "before": old_nickname,
            "after": user.nickname,
        }
        changed_names.append("昵称")

    if "email" in update_fields:
        changes["email"] = {
            "before": old_email,
            "after": user.email,
        }
        changed_names.append("邮箱")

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
        changed_names.append("头像")

    try:
        create_operation_log(
            operator=user,
            module="users",
            action="users.profile_update",
            action_name="修改个人资料",
            summary=(
                f"用户 {user.username} 修改了"
                f"{'、'.join(changed_names)}。"
            ),
            target_type="user",
            target_id=user.pk,
            target_name=user.username,
            changes=changes,
            audit_context=audit_context,
        )
    except Exception:
        if (
            "avatar" in update_fields
            and new_avatar_name
            and new_avatar_name != old_avatar_name
        ):
            avatar_storage = user._meta.get_field("avatar").storage
            delete_storage_object_safely(
                avatar_storage,
                new_avatar_name,
            )

        raise

    # 更换或清空头像后，删除原来的头像文件。
    if (
        "avatar" in data
        and old_avatar_name
        and old_avatar_name != new_avatar_name
    ):
        avatar_storage = user._meta.get_field("avatar").storage
        transaction.on_commit(
            lambda: delete_storage_object_safely(
                avatar_storage,
                old_avatar_name,
            )
        )

    return user
