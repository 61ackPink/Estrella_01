"""
-*- coding: utf-8 -*-
@File  : cache.py
@Author: 61ackPink
@Time : 2026/12/11 14:26
@Desc : 
"""
import logging
from collections.abc import Callable
from threading import Lock
from typing import TypeVar

from django.core.cache import cache

logger = logging.getLogger(__name__)

# 泛型，表示不同业务可以返回不同类型的数据。
T = TypeVar("T")

# 缓存未命中的标识，用于区分缓存不存在和缓存值为 None。
_MISSING = object()

# 创建32把锁，避免同一进程内多个请求同时加载相同的数据。
_cache_locks = tuple(Lock() for _ in range(32))


def get_cache_key(*parts: str | int) -> str:
    """
    根据传入的多个参数生成统一的缓存标识。

    Args:
        parts: 组成缓存标识的各个部分，不包含冒号和空白字符。

    Returns:
        使用冒号连接的缓存标识。
    """

    # 1. 将所有参数转换为字符串。
    keys = [str(part) for part in parts]

    # 2. 检查缓存标识是否有效。
    if not keys or any(
            not key or ":" in key or any(char.isspace() for char in key)
            for key in keys
    ):
        raise ValueError("缓存标识不能为空，且不能包含冒号或空白字符。")

    # 3. 使用冒号拼接缓存标识。
    return ":".join(keys)


def get_or_load(key: str, *, loader: Callable[[], T], timeout: int,) -> T:
    """
    优先读取缓存，缓存不存在时获取最新数据并写入缓存。

    Args:
        key: 缓存标识。
        loader: 用于获取最新数据的无参数函数。
        timeout: 缓存有效时间，单位为秒。

    Returns:
        缓存中的数据或重新获取的数据。
    """

    # 1. 尝试读取缓存。
    data = cache.get(key, _MISSING)

    # 2. 缓存存在，直接返回。
    if data is not _MISSING:
        logger.debug("缓存命中")
        return data

    # 3. 根据缓存标识选择对应的锁。
    lock = _cache_locks[hash(key) % len(_cache_locks)]

    with lock:
        # 4. 获取锁后再次检查缓存。
        #    其他请求可能已经完成了数据获取并写入缓存。
        data = cache.get(key, _MISSING)

        if data is not _MISSING:
            logger.debug("等待后缓存命中")
            return data

        # 5. 缓存不存在，调用业务提供的函数获取最新数据。
        logger.debug("缓存未命中，开始获取最新数据")
        data = loader()

        # 6. 获取成功后写入缓存。
        #    如果 loader 抛出异常，不会执行缓存写入。
        cache.set(key, data, timeout=timeout)

        # 7. 返回最新数据。
        return data