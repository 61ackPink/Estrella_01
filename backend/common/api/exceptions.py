"""DRF 全局异常响应适配。"""

from django.http import Http404
from rest_framework import exceptions, status
from rest_framework.views import exception_handler


def _get_exception_message(exc, status_code):
    """返回稳定的总体错误提示，不暴露底层异常详情。"""
    if isinstance(exc, exceptions.ValidationError):
        return "请求数据校验失败。"
    if isinstance(exc, (exceptions.NotAuthenticated, exceptions.AuthenticationFailed)):
        return "身份认证失败，请重新登录。"
    if isinstance(exc, exceptions.PermissionDenied):
        return "当前账号没有执行此操作的权限。"
    if isinstance(exc, (exceptions.NotFound, Http404)):
        return "请求的资源不存在。"
    if isinstance(exc, exceptions.MethodNotAllowed):
        return "请求方法不受支持。"
    if isinstance(exc, exceptions.Throttled):
        return "请求过于频繁，请稍后再试。"
    if isinstance(exc, exceptions.ParseError):
        return "请求内容格式不正确。"
    if isinstance(exc, exceptions.UnsupportedMediaType):
        return "请求内容类型不受支持。"

    status_messages = {
        status.HTTP_400_BAD_REQUEST: "请求参数不正确。",
        status.HTTP_401_UNAUTHORIZED: "身份认证失败，请重新登录。",
        status.HTTP_403_FORBIDDEN: "当前账号没有执行此操作的权限。",
        status.HTTP_404_NOT_FOUND: "请求的资源不存在。",
        status.HTTP_405_METHOD_NOT_ALLOWED: "请求方法不受支持。",
        status.HTTP_429_TOO_MANY_REQUESTS: "请求过于频繁，请稍后再试。",
    }
    if status_code >= status.HTTP_500_INTERNAL_SERVER_ERROR:
        return "服务器处理请求时发生错误。"
    return status_messages.get(status_code, "请求处理失败。")


def custom_exception_handler(exc, context):
    """保留 DRF 错误详情结构，并补充统一的总体业务提示。"""
    response = exception_handler(exc, context)
    if response is not None:
        response.message = _get_exception_message(exc, response.status_code)
    return response
