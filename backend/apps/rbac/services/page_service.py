"""
-*- coding: utf-8 -*-
@File  : page_service.py
@Author: 61ackPink
@Time  : 2026/11/03
@Desc  : 页面业务
"""

from django.db import transaction

from apps.rbac.exceptions import PageManageError
from apps.rbac.models import Page


@transaction.atomic
def create_page(
    *,
    name,
    code,
    page_type=Page.Type.PAGE,
    parent_id=None,
    route_path="",
    icon="",
    sort_order=0,
    is_visible=True,
    is_active=True,
):
    """创建目录或页面。"""
    parent = None

    if parent_id is not None:
        try:
            parent = Page.objects.get(pk=parent_id)
        except Page.DoesNotExist as exc:
            raise PageManageError(
                "上级页面不存在。",
                code="parent_page_not_found",
            ) from exc

        if parent.page_type != Page.Type.DIRECTORY:
            raise PageManageError(
                "上级页面必须是目录。",
                code="parent_must_be_directory",
            )

    page = Page(
        name=name,
        code=code,
        page_type=page_type,
        parent=parent,
        route_path=route_path,
        icon=icon,
        sort_order=sort_order,
        is_visible=is_visible,
        is_active=is_active,
    )

    page.full_clean()
    page.save()

    return page


def get_page_tree():
    """把页面数据整理成树形结构。"""
    pages = Page.objects.all().order_by(
        "sort_order",
        "id",
    )

    page_nodes = {}

    for page in pages:
        page_nodes[page.pk] = {
            "id": page.pk,
            "name": page.name,
            "code": page.code,
            "page_type": page.page_type,
            "page_type_label": page.get_page_type_display(),
            "parent_id": page.parent_id,
            "route_path": page.route_path,
            "icon": page.icon,
            "sort_order": page.sort_order,
            "is_visible": page.is_visible,
            "is_active": page.is_active,
            "children": [],
        }

    root_pages = []

    for page in pages:
        current_node = page_nodes[page.pk]
        parent_node = page_nodes.get(page.parent_id)

        if parent_node:
            parent_node["children"].append(
                current_node,
            )
        else:
            root_pages.append(current_node)

    return root_pages
