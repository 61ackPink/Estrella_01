"""
-*- coding: utf-8 -*-
@File  : session.py
@Author: 61ackPink
@Time : 2026/12/11 15:22
@Desc : 统一管理第三方 HTTP 请求的 Session，后续海外仓、电商平台、第三方数据平台都可以使用
"""

import logging
from http.cookiejar import DefaultCookiePolicy
from threading import local

import requests

logger = logging.getLogger(__name__)

# 每个线程拥有独立的存储空间，用于保存 HTTP 会话。
_thread_local = local()


class RejectCookies(DefaultCookiePolicy):
    """
    禁止 Session 自动保存服务端返回的 Cookie，
    避免不同第三方账号之间共享登录信息。
    """

    def set_ok(self, cookie, request):
        return False


def get_session() -> requests.Session:
    """
    获取当前线程的 HTTP 会话。

    当前线程已经存在会话时直接复用，
    不存在时创建新的会话。

    Returns:
        当前线程的 Session 对象。
    """

    # 1. 获取当前线程已经创建的 Session。
    session = getattr(_thread_local, "session", None)

    # 2. 已经存在 Session，直接复用。
    if session is not None:
        logger.debug("复用 HTTP Session")
        return session

    # 3. 创建新的 HTTP 会话。
    session = requests.Session()

    # 4. 禁止自动保存服务端返回的 Cookie。
    session.cookies.set_policy(RejectCookies())

    # 5. 将 Session 保存到当前线程。
    _thread_local.session = session

    logger.debug("创建 HTTP Session")

    return session


def close_session() -> None:
    """
    关闭当前线程的 HTTP 会话，释放连接池资源。
    """

    # 1. 获取当前线程的 Session。
    session = getattr(_thread_local, "session", None)

    # 2. 如果没有创建过会话，则无需处理。
    if session is None:
        return

    # 3. 关闭会话并释放连接池。
    session.close()

    # 4. 删除当前线程保存的 Session。
    del _thread_local.session

    logger.debug("关闭 HTTP Session")

