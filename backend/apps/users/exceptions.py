"""
-*- coding: utf-8 -*-
@File  : exceptions.py
@Author: 61ackPink
@Time  : 2026/10/23
@Desc  : 用户模块业务异常
"""


class UserLoginError(Exception):
    """用户登录业务异常。"""

    def __init__(self, message, *, code="login_failed"):
        super().__init__(message)

        self.message = message
        self.code = code


class PasswordChangeError(Exception):
    """修改密码业务异常。"""

    def __init__(self, message, *, code="password_change_failed"):
        super().__init__(message)

        self.message = message
        self.code = code


class UserReviewError(Exception):
    """审核用户时出现的错误。"""

    def __init__(self, message, *, code="user_review_failed"):
        super().__init__(message)

        self.message = message
        self.code = code


class RegistrationLimitError(Exception):
    """注册次数超过限制。"""

    def __init__(
            self,
            message,
            *,
            code="registration_limit_exceeded",
    ):
        super().__init__(message)

        self.message = message
        self.code = code


class UserManageError(Exception):
    """修改用户时出现的错误。"""

    def __init__(
            self,
            message,
            *,
            code="user_manage_failed",
    ):
        super().__init__(message)

        self.message = message
        self.code = code
