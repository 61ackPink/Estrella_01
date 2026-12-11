"""
-*- coding: utf-8 -*-
@File  : timer.py
@Author: 61ackPink
@Time : 2026/12/11 11:47
@Desc : 公共耗时统计工具
"""

import logging
from contextlib import contextmanager
from time import perf_counter


@contextmanager
def timer(logger: logging.Logger, name: str):
    """
    统计指定代码块的执行耗时，并输出调试日志。

    Args:
        logger: 调用方的日志对象。
        name: 当前操作名称。
    """

    # 1. 记录开始时间
    start_time = perf_counter()

    try:
        # 2. 执行 with 中的业务代码。
        yield
    finally:
        # 3. 计算执行耗时，将秒转换为毫秒。
        elapsed_ms = (perf_counter() - start_time) * 1000

        # 4. 输出耗时日志，保留两位小数。
        logger.debug("%s，耗时 %.2fms", name, elapsed_ms)
