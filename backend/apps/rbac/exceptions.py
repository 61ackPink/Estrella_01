"""
-*- coding: utf-8 -*-
@File  : exceptions.py
@Author: 61ackPink
@Time  : 2026/11/03
@Desc  : RBAC业务异常
"""


class RoleManageError(Exception):
    """角色管理错误。"""

    def __init__(self, message, code="role_manage_error"):
        self.message = message
        self.code = code
        super().__init__(message)


class PageManageError(Exception):
    """页面管理错误。"""

    def __init__(self, message, code="page_manage_error"):
        self.message = message
        self.code = code
        super().__init__(message)


class PermissionManageError(Exception):
    """操作权限管理错误。"""

    def __init__(
        self,
        message,
        code="permission_manage_error",
    ):
        self.message = message
        self.code = code
        super().__init__(message)


class RoleAuthorizationError(Exception):
    """角色授权错误。"""

    def __init__(
        self,
        message,
        code="role_authorization_error",
        status_code=400,
    ):
        self.message = message
        self.code = code
        self.status_code = status_code
        super().__init__(message)
