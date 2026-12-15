"""
-*- coding: utf-8 -*-
@File  : middleware.py
@Author: 61ackPink
@Time : 2026/12/15 11:38
@Desc : API 请求及 SQL 执行性能监控中间件
"""

import logging
from time import perf_counter

from django.db import connection

from common.database.monitor import SQLMonitor


logger = logging.getLogger(__name__)


class SQLMonitorMiddleware:
    """监控每次 API 请求的 SQL 执行情况和接口耗时。"""

    def __init__(self, get_response):
        """
        初始化中间件。

        Args:
            get_response: Django 提供的后续请求处理函数。
        """
        self.get_response = get_response

    def __call__(self, request):
        """
        统计当前请求的 SQL 执行次数和耗时。

        Args:
            request: 当前 HTTP 请求对象。

        Returns:
            Django 原始 HTTP 响应对象。
        """

        # 1. 仅监控 API 请求。
        if not request.path.startswith("/api/"):
            return self.get_response(request)

        # 2. 为当前请求创建独立的 SQL 监控实例。
        monitor = SQLMonitor()

        # 3. 记录接口开始执行的时间。
        start_time = perf_counter()

        try:
            # 4. 开启 SQL 监控，执行后续业务逻辑。
            with connection.execute_wrapper(monitor):
                return self.get_response(request)

        finally:
            # 5. 计算接口总耗时。
            elapsed_ms = (perf_counter() - start_time) * 1000

            # 6. 输出接口性能统计。
            logger.debug(
                "%s %s | SQL 次数：%d | SQL 耗时：%.2fms | 接口耗时：%.2fms",
                request.method,
                request.path,
                monitor.query_count,
                monitor.total_time,
                elapsed_ms,
            )