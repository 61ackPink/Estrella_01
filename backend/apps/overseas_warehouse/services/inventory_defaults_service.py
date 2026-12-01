"""
-*- coding: utf-8 -*-
@File  : inventory_defaults_service.py
@Author: 61ackPink
@Time  : 2026/12/01
@Desc  : 读取和保存库存页的默认选择
"""

from django.db import transaction

from apps.audit.services import create_operation_log
from apps.overseas_warehouse.exceptions import ConnectionServiceError
from apps.overseas_warehouse.models import DisabledWarehouse, InventoryDefaults, OverseasWarehouseConnection
from apps.overseas_warehouse.services.connection_access import build_provider_adapter, get_active_connection


def read_inventory_defaults():
    """读取平台默认账号。已停用的账号仍可看到原设置，但标记为不可用。"""
    saved = InventoryDefaults.objects.filter(pk=1).values(
        "default_connection_id", "default_connection__is_active",
    ).first() or {}
    return {
        "default_connection_id": saved.get("default_connection_id"),
        "default_connection_available": bool(saved.get("default_connection__is_active")),
    }


@transaction.atomic
def save_inventory_defaults(*, default_connection_id, operator, audit_context):
    """设置或清除平台默认账号，状态实际变化时记录审计。"""
    if default_connection_id is not None:
        # 先锁连接再保存偏好，和停用、删除连接使用同样的顺序。
        candidate = _locked_connection(default_connection_id)
        if not candidate.is_active:
            raise ConnectionServiceError("connection_inactive", "不能将已停用的连接设为默认账号。")
    saved, _ = InventoryDefaults.objects.select_for_update().get_or_create(pk=1)
    before = saved.default_connection_id
    if before != default_connection_id:
        saved.default_connection_id = default_connection_id
        saved.save(update_fields=["default_connection"])
        create_operation_log(
            operator=operator, module="overseas_warehouse",
            action="overseas_warehouse_defaults.update", action_name="修改库存默认账号",
            target_type="overseas_warehouse_inventory_defaults", target_id=saved.pk,
            changes={"default_connection_id": {"before": before, "after": default_connection_id}},
            audit_context=audit_context,
        )
    return {
        "default_connection_id": default_connection_id,
        "default_connection_available": default_connection_id is not None,
    }


def read_connection_defaults(connection_id):
    """只读本地保存的默认地区和仓库，不为打开配置页请求 ERP。"""
    defaults = OverseasWarehouseConnection.objects.filter(pk=connection_id).values(
        "default_site_code", "default_warehouse_code",
    ).first()
    if defaults is None:
        raise ConnectionServiceError("connection_not_found", "海外仓连接不存在。")
    return defaults


def save_connection_defaults(*, connection_id, default_site_code, default_warehouse_code, operator, audit_context):
    """保存一组地区和仓库默认值。清除默认值时不需要访问 ERP。"""
    if default_site_code is None and default_warehouse_code is not None:
        raise ConnectionServiceError("default_site_required", "请先选择默认地区。")
    original = None
    warehouses = []
    if default_site_code is not None:
        original = get_active_connection(connection_id)
        # ERP 可能响应较慢，先取清单，再锁住连接做最终校验和保存。
        warehouses = build_provider_adapter(original).list_warehouses()
    return _save_connection_defaults(
        connection_id, original, warehouses, default_site_code, default_warehouse_code, operator, audit_context,
    )


@transaction.atomic
def _save_connection_defaults(connection_id, original, warehouses, site_code, warehouse_code, operator, audit_context):
    """锁住连接复核账号和仓库开关，再将默认值和审计一起保存。"""
    current = _locked_connection(connection_id)
    if original is not None:
        if not current.is_active or original.credential_ciphertext != current.credential_ciphertext:
            raise ConnectionServiceError("connection_changed", "设置期间连接已变更，请重新选择默认仓库。")
        _validate_region_and_warehouse(current, warehouses, site_code, warehouse_code)

    defaults = {"default_site_code": site_code, "default_warehouse_code": warehouse_code}
    changes = {}
    for field, value in defaults.items():
        before = getattr(current, field)
        if before != value:
            changes[field] = {"before": before, "after": value}
            setattr(current, field, value)
    if changes:
        current.save(update_fields=[*changes, "updated_at"])
        create_operation_log(
            operator=operator, module="overseas_warehouse",
            action="overseas_warehouse_defaults.update_connection", action_name="修改连接默认地区和仓库",
            target_type="overseas_warehouse_connection", target_id=current.pk, target_name=current.name,
            changes=changes, audit_context=audit_context,
        )
    return defaults


def _locked_connection(connection_id):
    """获取本次要保存的连接，并沿用现有的连接不存在提示。"""
    current = OverseasWarehouseConnection.objects.select_for_update().filter(pk=connection_id).first()
    if current is None:
        raise ConnectionServiceError("connection_not_found", "海外仓连接不存在。")
    return current


def _validate_region_and_warehouse(connection, warehouses, site_code, warehouse_code):
    """只允许选当前账号下仍启用、且归属地区正确的仓库。"""
    disabled = set(DisabledWarehouse.objects.filter(connection=connection).values_list("warehouse_code", flat=True))
    enabled_in_region = {
        warehouse["warehouse_code"] for warehouse in warehouses
        if warehouse["site_code"] == site_code and warehouse["warehouse_code"].casefold() not in disabled
    }
    if not enabled_in_region:
        raise ConnectionServiceError("default_site_unavailable", "该地区没有可用仓库，请重新选择。")
    if warehouse_code is not None and warehouse_code not in enabled_in_region:
        raise ConnectionServiceError("default_warehouse_unavailable", "该仓库不在所选地区的可用仓库中。")
