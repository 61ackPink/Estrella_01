"""
-*- coding: utf-8 -*-
@File  : page_service.py
@Author: 61ackPink
@Time  : 2026/11/03
@Desc  : 页面业务
"""

from django.db import IntegrityError, transaction
from django.db.models.deletion import ProtectedError

from apps.audit.services import create_operation_log
from apps.rbac.exceptions import PageManageError
from apps.rbac.models import Page, RolePage
from common.database import is_unique_constraint_violation


_PARENT_NOT_PROVIDED = object()


@transaction.atomic
def create_page(
    *,
    name,
    code,
    page_type=Page.Type.PAGE,
    parent_id=None,
    route_path="",
    icon="",
    component_key=None,
    sort_order=0,
    is_visible=True,
    is_active=True,
    operator,
    audit_context=None,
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
        component_key=component_key,
        sort_order=sort_order,
        is_visible=is_visible,
        is_active=is_active,
    )

    page.full_clean()
    _save_page(page)

    create_operation_log(
        operator=operator,
        module="rbac",
        action="pages.create",
        action_name="创建页面",
        target_type="page",
        target_id=page.pk,
        target_name=page.name,
        changes={
            "page": {
                "after": _build_page_snapshot(page),
            },
        },
        audit_context=audit_context,
    )

    return page


@transaction.atomic
def update_page(
    *,
    page_id,
    parent_id=_PARENT_NOT_PROVIDED,
    operator,
    audit_context=None,
    **data,
):
    """修改目录或页面。"""
    try:
        page = Page.objects.select_for_update().get(
            pk=page_id,
        )
    except Page.DoesNotExist as exc:
        raise PageManageError(
            "页面不存在。",
            code="page_not_found",
        ) from exc

    new_page_type = data.get(
        "page_type",
        page.page_type,
    )

    if (
        new_page_type == Page.Type.PAGE
        and page.children.exists()
    ):
        raise PageManageError(
            "这个目录还有下级页面，不能改成普通页面。",
            code="page_has_children",
        )

    parent = None

    if parent_id is not _PARENT_NOT_PROVIDED:
        if parent_id is not None:
            try:
                parent = Page.objects.get(
                    pk=parent_id,
                )
            except Page.DoesNotExist as exc:
                raise PageManageError(
                    "上级页面不存在。",
                    code="parent_page_not_found",
                ) from exc

            if parent.pk == page.pk:
                raise PageManageError(
                    "不能把页面自己设置为上级目录。",
                    code="page_parent_self",
                )

            if parent.page_type != Page.Type.DIRECTORY:
                raise PageManageError(
                    "上级页面必须是目录。",
                    code="parent_must_be_directory",
                )

            current_parent = parent

            while current_parent is not None:
                if current_parent.pk == page.pk:
                    raise PageManageError(
                        "不能把下级页面设置为上级目录。",
                        code="page_parent_cycle",
                    )

                current_parent = current_parent.parent

    old_snapshot = _build_page_snapshot(page)
    parent_changed = (
        parent_id is not _PARENT_NOT_PROVIDED
        and page.parent_id != parent_id
    )
    old_ancestor_ids = (
        _get_ancestor_ids(page)
        if parent_changed
        else set()
    )
    update_fields = []

    for field, value in data.items():
        if getattr(page, field) != value:
            setattr(page, field, value)
            update_fields.append(field)

    if parent_changed:
        page.parent = parent
        update_fields.append("parent")

    if not update_fields:
        raise PageManageError(
            "页面信息没有变化。",
            code="page_not_changed",
        )

    page.full_clean()
    changed_fields = list(update_fields)
    update_fields.append("updated_at")
    _save_page(page, update_fields=update_fields)

    if parent_changed:
        _sync_role_pages_after_move(
            page=page,
            old_ancestor_ids=old_ancestor_ids,
        )

    new_snapshot = _build_page_snapshot(page)
    changes = {
        field: {
            "before": old_snapshot[field],
            "after": new_snapshot[field],
        }
        for field in changed_fields
    }

    create_operation_log(
        operator=operator,
        module="rbac",
        action="pages.update",
        action_name="修改页面",
        target_type="page",
        target_id=page.pk,
        target_name=page.name,
        changes=changes,
        audit_context=audit_context,
    )

    return page


def _sync_role_pages_after_move(*, page, old_ancestor_ids):
    """页面移动后同步受影响角色的目录授权。"""
    page_relations = list(
        Page.objects.values_list("id", "parent_id")
    )
    parent_ids = {
        page_id: parent_id
        for page_id, parent_id in page_relations
    }
    subtree_ids = _get_subtree_ids(
        page_id=page.pk,
        page_relations=page_relations,
    )
    role_ids = set(
        RolePage.objects.filter(
            page_id__in=subtree_ids,
        ).values_list("role_id", flat=True)
    )

    if not role_ids:
        return

    for role_id in role_ids:
        assigned_page_ids = set(
            RolePage.objects.filter(role_id=role_id).values_list(
                "page_id",
                flat=True,
            )
        )
        required_ancestor_ids = set()

        for assigned_page_id in assigned_page_ids:
            parent_id = parent_ids.get(assigned_page_id)

            while parent_id is not None:
                required_ancestor_ids.add(parent_id)
                parent_id = parent_ids.get(parent_id)

        missing_ancestor_ids = (
            required_ancestor_ids - assigned_page_ids
        )
        RolePage.objects.bulk_create(
            [
                RolePage(role_id=role_id, page_id=page_id)
                for page_id in missing_ancestor_ids
            ],
            ignore_conflicts=True,
        )

        stale_ancestor_ids = (
            set(old_ancestor_ids) - required_ancestor_ids
        )
        if stale_ancestor_ids:
            RolePage.objects.filter(
                role_id=role_id,
                page_id__in=stale_ancestor_ids,
            ).delete()


def _get_ancestor_ids(page):
    """返回页面当前的所有上级目录编号。"""
    ancestor_ids = set()
    parent = page.parent

    while parent is not None:
        ancestor_ids.add(parent.pk)
        parent = parent.parent

    return ancestor_ids


def _get_subtree_ids(*, page_id, page_relations):
    """返回页面自身及全部下级页面编号。"""
    children_by_parent = {}

    for child_id, parent_id in page_relations:
        children_by_parent.setdefault(parent_id, []).append(child_id)

    subtree_ids = {page_id}
    pending_ids = [page_id]

    while pending_ids:
        current_id = pending_ids.pop()
        new_child_ids = [
            child_id
            for child_id in children_by_parent.get(current_id, [])
            if child_id not in subtree_ids
        ]
        subtree_ids.update(new_child_ids)
        pending_ids.extend(new_child_ids)

    return subtree_ids


@transaction.atomic
def delete_page(
    *,
    page_id,
    operator,
    audit_context=None,
):
    """删除没有被使用的页面。"""
    try:
        page = Page.objects.select_for_update().get(
            pk=page_id,
        )
    except Page.DoesNotExist as exc:
        raise PageManageError(
            "页面不存在。",
            code="page_not_found",
        ) from exc

    if page.children.exists():
        raise PageManageError(
            "这个页面还有下级页面，不能删除。",
            code="page_has_children",
        )

    if page.role_relations.exists():
        raise PageManageError(
            "这个页面已经分配给角色，不能删除。",
            code="page_in_use_by_role",
        )

    if page.permissions.exists():
        raise PageManageError(
            "这个页面已经关联操作权限，不能删除。",
            code="page_has_permissions",
        )

    page_id_snapshot = page.pk
    page_snapshot = _build_page_snapshot(page)

    try:
        page.delete()
    except ProtectedError as exc:
        raise PageManageError(
            "这个页面正在被其他数据使用，不能删除。",
            code="page_delete_protected",
        ) from exc

    create_operation_log(
        operator=operator,
        module="rbac",
        action="pages.delete",
        action_name="删除页面",
        target_type="page",
        target_id=page_id_snapshot,
        target_name=page_snapshot["name"],
        changes={
            "page": {
                "before": page_snapshot,
            },
        },
        audit_context=audit_context,
    )


def _build_page_snapshot(page):
    """整理操作日志中的页面快照。"""
    parent = page.parent

    return {
        "name": page.name,
        "code": page.code,
        "page_type": page.page_type,
        "parent": (
            {
                "id": parent.pk,
                "code": parent.code,
                "name": parent.name,
            }
            if parent
            else None
        ),
        "route_path": page.route_path,
        "icon": page.icon,
        "component_key": page.component_key,
        "sort_order": page.sort_order,
        "is_visible": page.is_visible,
        "is_active": page.is_active,
    }


def _save_page(page, **save_kwargs):
    """保存页面，并转换能够确认来源的编码唯一冲突。"""
    try:
        with transaction.atomic():
            page.save(**save_kwargs)
    except IntegrityError as exc:
        if not is_unique_constraint_violation(exc):
            raise

        if Page.objects.exclude(pk=page.pk).filter(
            code__iexact=page.code,
        ).exists():
            raise PageManageError(
                "这个页面编码已经被使用。",
                code="page_code_conflict",
            ) from exc

        raise


def build_page_tree(pages):
    """把指定页面整理成树形结构。"""
    pages = list(pages)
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
            "component_key": page.component_key,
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


def get_page_tree():
    """返回后台管理使用的完整页面树。"""
    pages = Page.objects.all().order_by(
        "sort_order",
        "id",
    )

    return build_page_tree(pages)
