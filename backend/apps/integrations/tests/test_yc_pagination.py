"""
-*- coding: utf-8 -*-
@File  : test_yc_pagination.py
@Author: 61ackPink
@Time  : 2026/12/15
@Desc  : 验证元仓分页并发、返回顺序和完整性检查
"""

from threading import Barrier, Event, get_ident
from unittest import TestCase
from unittest.mock import patch

from apps.integrations.warehouse.yc.common.http import YcRequestsError
from apps.integrations.warehouse.yc.common.pagination import read_all_pages


class YcPaginationTests(TestCase):
    def test_parallel_pages_preserve_order_and_partial_last_page(self):
        """让第三页先完成，检查两页确实同时执行，返回数据仍按页码排列。"""
        both_started = Barrier(2, timeout=5)
        third_ready = Event()
        caller = get_ident()

        def get_page(*, page, code):
            self.assertEqual(code, "055")
            if page == 1:
                self.assertEqual(get_ident(), caller)
            if page in (2, 3):
                both_started.wait()
                if page == 2:
                    self.assertTrue(third_ready.wait(5))
                else:
                    third_ready.set()
            start = (page - 1) * 2
            return {"total": 9, "list": list(range(start, min(start + 2, 9)))}

        result = read_all_pages(get_page, page_size=2, max_workers=2, code="055")
        self.assertEqual(result, (9, list(range(9))))

    def test_default_and_small_queries_skip_thread_pool(self):
        with patch("apps.integrations.warehouse.yc.common.pagination.ThreadPoolExecutor") as pool:
            for total, options in [(0, {}), (1, {"max_workers": 3}), (2, {"max_workers": 3}), (4, {})]:
                def get_page(*, page):
                    return {"total": total, "list": [page] if total else []}

                result = read_all_pages(get_page, page_size=1, **options)
                self.assertEqual(result, (total, list(range(1, total + 1))))
            pool.assert_not_called()

    def test_failed_page_stops_later_batches(self):
        for error in ("yc_timeout", "yc_page_total_changed", "yc_invalid_response"):
            with self.subTest(error=error):
                requested = []

                def get_page(*, page):
                    requested.append(page)
                    if page == 2:
                        if error == "yc_timeout":
                            raise YcRequestsError(error, "请求超时")
                        if error == "yc_page_total_changed":
                            return {"total": 6, "list": [page]}
                        return {"total": 5, "list": []}
                    return {"total": 5, "list": [page]}

                with self.assertRaises(YcRequestsError) as raised:
                    read_all_pages(get_page, page_size=1, max_workers=2)
                self.assertEqual(raised.exception.code, error)
                self.assertLessEqual(max(requested), 3)
