"""
-*- coding: utf-8 -*-
@File  : monitor.py
@Author: 61ackPink
@Time : 2026/12/15
@Desc : 公共 SQL 性能监控工具
"""

from time import perf_counter


class SQLMonitor:
    """统计数据库 SQL 执行次数和耗时。"""

    def __init__(self):
        """初始化统计数据。"""

        # 1. SQL 执行总次数。
        self.query_count = 0

        # 2. SQL 累计耗时，单位为毫秒。
        self.total_time = 0.0

        # 3. 记录每种 SQL 语句的执行次数。
        self.query_stats = {}

    def __call__(self, execute, sql, params, many, context):
        """
        拦截并统计每一次 SQL 执行。

        Args:
            execute: Django 原始 SQL 执行函数。
            sql: 待执行的 SQL 语句。
            params: SQL 参数。
            many: 是否批量执行。
            context: 当前数据库执行上下文。

        Returns:
            原始 SQL 执行结果。
        """

        # 1. 记录 SQL 开始执行的时间。
        start_time = perf_counter()

        try:
            # 2. 执行原始 SQL，并返回执行结果。
            return execute(sql, params, many, context)

        finally:
            # 3. 计算本次 SQL 执行耗时。
            elapsed_ms = (perf_counter() - start_time) * 1000

            # 4. 累加执行次数和耗时。
            self.query_count += 1
            self.total_time += elapsed_ms

            # 5. 统计相同 SQL 模板的执行次数。
            self.query_stats[sql] = self.query_stats.get(sql, 0) + 1