"""
-*- coding: utf-8 -*-
@File  : models.py
@Author: 61ackPink
@Time  : 2026/10/22
@Desc  : 用户基础模型
"""

from pathlib import Path
from uuid import uuid4

from django.contrib.auth.base_user import AbstractBaseUser
from django.core.validators import RegexValidator
from django.db import models
from django.utils import timezone

def user_upload_avatar_path(instance, filename):
    """
    生成用户头像的保存路径
    不直接上传用户上传的文件的原始文件名,避免重名和字符串等问题
    """
    suffix = Path(filename).suffix.lower()
    random_filename = f"{uuid4().hex}{suffix}"

    return f"users/avatars/{random_filename}"


class User(AbstractBaseUser):
    """用户模型"""

    class Status(models.TextChoices):
        """用户账号状态。"""
        PENDING_REVIEW = "pending_review", "待审核"
        PENDING_ACTIVATION = "pending_activation", "待激活"
        ACTIVE = "active", "正常"
        DISABLED = "disabled", "已停用"
        REJECTED = "rejected", "审核拒绝"

    # 用户名验证
    username_validator = RegexValidator(
        regex=r"^[A-Za-z0-9][A-Za-z0-9._-]{1,19}$",
        message=(
            "用户名长度必须为 2～20 个字符，"
            "只能包含大小写英文字母、数字、点、下划线和短横线，"
            "并且必须以英文字母或数字开头。"
        ),
    )

    username = models.CharField(
        "用户名",
        max_length=20,
        unique=True,
        validators=[username_validator],
        help_text="用户登录账号"
    )
    nickname = models.CharField(
        "昵称",
        max_length=100,
        help_text="展示在页面的名称"
    )
    avatar = models.ImageField(
        "头像",
        upload_to=user_upload_avatar_path,
        blank=True,
        default="",
        help_text="用户头像文件路径。",
    )
    email = models.EmailField(
        "邮箱",
        max_length=254,
        unique=True,
        null=True,
        blank=True,
        help_text="用于联系,邀请和密码恢复,邮箱必须唯一"
    )
    role = models.ForeignKey(
        "rbac.Role",
        verbose_name="角色",
        on_delete=models.PROTECT,
        related_name="users",
        null=True,
        blank=True,
        help_text="用户所属的主要角色。",
    )
    status = models.CharField(
        "账号状态",
        max_length=32,
        choices=Status.choices,
        default=Status.PENDING_REVIEW,
        db_index=True,
    )
    is_root = models.BooleanField(
        "根管理员",
        default=False,
        help_text="根管理员可以绕过具体的角色授权数据。",
    )
    token_version = models.PositiveIntegerField(
        "Token 版本",
        default=1,
        help_text="增加版本号可以使该用户已经签发的旧 JWT 失效。",
    )
    password_changed_at = models.DateTimeField(
        "密码修改时间",
        null=True,
        blank=True,
    )
    created_at = models.DateTimeField(
        "创建时间",
        auto_now_add=True,
    )
    updated_at = models.DateTimeField(
        "更新时间",
        auto_now=True,
    )
    reviewed_at = models.DateTimeField(
        "审核时间",
        null=True,
        blank=True,
    )
    reviewed_by = models.ForeignKey(
        "self",
        verbose_name="审核人",
        on_delete=models.SET_NULL,
        related_name="reviewed_users",
        null=True,
        blank=True,
    )
    review_reason = models.CharField(
        "审核说明",
        max_length=500,
        blank=True,
        default="",
    )

    USERNAME_FIELD = "username"

    class Meta:
        verbose_name = "用户"
        verbose_name_plural = "用户"
        ordering = ["-created_at"]

    def __str__(self):
        """返回便于日志和调试识别的用户名称。"""
        return self.username

    def save(self, *args, **kwargs):
        """保存前清理用户名空白，并统一邮箱格式。"""
        self.username = self.username.strip()

        if self.email:
            self.email = self.email.strip().lower()

        super().save(*args, **kwargs)

    def set_password(self, raw_password):
        """设置密码哈希，并记录密码修改时间。"""
        super().set_password(raw_password)
        self.password_changed_at = timezone.now()

    def can_login(self):
        """判断用户当前是否允许登录。"""
        return self.status == self.Status.ACTIVE

    def invalidate_tokens(self):
        """
        增加 Token 版本，使该用户已经签发的旧 JWT 全部失效。

        调用该方法后仍需由调用方执行 save() 保存。
        """
        self.token_version += 1