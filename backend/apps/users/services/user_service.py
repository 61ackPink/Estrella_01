"""
-*- coding: utf-8 -*-
@File  : user_service.py
@Author: 61ackPink
@Time  : 2026/10/22
@Desc  : 用户业务服务
"""

from django.contrib.auth.password_validation import validate_password
from django.db import transaction

from apps.users.models import User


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
def update_user_profile(*, user, **data):
    """修改用户自己的资料。"""
    update_fields = []
    old_avatar_name = user.avatar.name if user.avatar else ""

    for field, value in data.items():
        setattr(user, field, value)
        update_fields.append(field)

    if update_fields:
        update_fields.append("updated_at")
        user.save(update_fields=update_fields)

    new_avatar_name = user.avatar.name if user.avatar else ""

    # 更换或清空头像后，删除原来的头像文件。
    if (
        "avatar" in data
        and old_avatar_name
        and old_avatar_name != new_avatar_name
    ):
        avatar_storage = user._meta.get_field("avatar").storage
        transaction.on_commit(
            lambda: avatar_storage.delete(old_avatar_name)
        )

    return user
