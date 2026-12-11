"""
-*- coding: utf-8 -*-
@File  : session.py
@Author: 61ackPink
@Time : 2026/12/11 15:22
@Desc : 统一管理第三方 HTTP 请求的 Session，后续海外仓、电商平台、第三方数据平台都可以使用
"""

import atexit
import logging
from http.cookiejar import DefaultCookiePolicy
from threading import Lock, local

import requests
from requests.adapters import HTTPAdapter

from common.http.config import pool_config


logger = logging.getLogger(__name__)


# ================== HTTP 会话配置 ==================

# 每个线程独立保存自己的 Session。
_thread_local = local()

# 多线程同时创建代理连接池时使用的锁。
_proxy_lock = Lock()


class RejectCookies(DefaultCookiePolicy):
    """
    禁止 Session 自动保存服务端返回的 Cookie，
    避免不同第三方账号之间共享登录信息。
    """

    def set_ok(self, cookie, request):
        return False


class SharedAdapter(HTTPAdapter):
    """
    公共 HTTP 适配器，支持多个线程共享底层连接池。
    """

    def proxy_manager_for(self, proxy, **proxy_kwargs):
        """
        获取代理连接池。

        使用锁保护代理连接池的创建过程，
        避免多个线程同时创建相同的代理连接池。
        """

        with _proxy_lock:
            return super().proxy_manager_for(proxy, **proxy_kwargs)


# ================== 公共连接池 ==================

# 根据公共配置创建共享 HTTPS 适配器。
# 同一个进程内只创建一次，供不同线程的 Session 使用。
_https_adapter = SharedAdapter(**pool_config)

# 进程正常退出时，统一关闭共享连接池。
atexit.register(_https_adapter.close)


class HttpSession(requests.Session):
    """
    自定义 HTTP 会话。

    每个线程拥有独立的 Session，
    不同线程之间共享底层 HTTPS 连接池。
    """

    def __init__(self):
        super().__init__()

        # 1. 关闭 requests 默认创建的 HTTPS 适配器。
        self.adapters["https://"].close()

        # 2. 挂载公共 HTTPS 适配器。
        self.mount("https://", _https_adapter)

        # 3. 禁止自动保存服务端返回的 Cookie。
        self.cookies.set_policy(RejectCookies())

    def close(self):
        """
        关闭当前会话，保留其他线程仍在使用的共享连接池。
        """

        # 1. 移除当前会话对共享适配器的引用。
        if self.adapters.get("https://") is _https_adapter:
            self.adapters.pop("https://")

        # 2. 释放当前会话独有的其他连接资源。
        super().close()


# ================== HTTP 会话管理 ==================

def get_session() -> requests.Session:
    """
    获取当前线程的 HTTP 会话。

    当前线程已经存在会话时直接复用，
    不存在时创建新的会话，并使用共享连接池。

    Returns:
        当前线程的 Session 对象。
    """

    # 1. 获取当前线程已经创建的 Session。
    session = getattr(_thread_local, "session", None)

    # 2. 已经存在 Session，直接复用。
    if session is not None:
        logger.debug("复用 HTTP Session")
        return session

    # 3. 创建使用共享连接池的 HTTP 会话。
    session = HttpSession()

    # 4. 将 Session 保存到当前线程。
    _thread_local.session = session

    logger.debug("创建 HTTP Session，使用共享连接池")

    return session


def close_session() -> None:
    """
    关闭当前线程的 HTTP 会话，保留公共 HTTPS 连接池。
    """

    # 1. 获取当前线程的 Session。
    session = getattr(_thread_local, "session", None)

    # 2. 如果没有创建过会话，则无需处理。
    if session is None:
        return

    # 3. 关闭当前会话。
    session.close()

    # 4. 删除当前线程保存的 Session。
    del _thread_local.session

    logger.debug("关闭 HTTP Session，保留共享连接池")