"""
-*- coding: utf-8 -*-
@File  : page_number.py
@Author: 61ackPink
@Time  : 2026/10/26
@Desc  : 接口分页
"""

from rest_framework.pagination import PageNumberPagination

from common.api.responses import CustomResponse


class StandardPageNumberPagination(PageNumberPagination):
    """项目通用分页。"""

    # 前端不传page_size时，每页默认返回20条
    page_size = 20

    # 允许前端通过page_size设置每页数量
    page_size_query_param = "page_size"

    # 每页最多返回100条，防止一次查询太多数据
    max_page_size = 100

    def get_paginated_response(self, data):
        """返回分页结果。"""
        return CustomResponse(
            data={
                "count": self.page.paginator.count,
                "page": self.page.number,
                "page_size": self.get_page_size(
                    self.request,
                ),
                "total_pages": self.page.paginator.num_pages,
                "results": data,
            },
            message="获取列表成功。",
        )