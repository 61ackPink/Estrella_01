"""
-*- coding: utf-8 -*-
@File  : warehouse_binding_service.py
@Author: 61ackPink
@Time  : 2026/11/30
@Desc  : 核对并保存管理员选中的仓库
"""

from django.db import IntegrityError, transaction

from apps.audit.services import create_operation_log
from apps.overseas_warehouse.exceptions import ConnectionServiceError
from apps.overseas_warehouse.models import OverseasWarehouseBinding, OverseasWarehouseConnection
from apps.overseas_warehouse.services.connection_access import build_yuancang_adapter, get_active_connection
from common.database import is_unique_constraint_violation


def bind_warehouse(*, connection_id, warehouse_code, operator, audit_context):
    """确认仓库属于该连接的账号，再保存从元仓核实过的资料。"""
    connection = get_active_connection(connection_id)
    # 请求元仓可能要等几秒，先查仓，再进事务锁连接，避免这段时间挡住配置编辑。
    warehouses = build_yuancang_adapter(connection).list_warehouses()
    selected = next((row for row in warehouses if row["warehouse_code"] == warehouse_code), None)
    if selected is None:
        raise ConnectionServiceError(
            "warehouse_not_available", "该连接未开通所选仓库，请重新读取仓库清单。",
        )
    if len(selected["name"] or "") > 200 or len(selected["site_code"] or "") > 100:
        raise ConnectionServiceError("yc_invalid_response", "元仓仓库名称或站点编码超出允许长度。")
    return _save_binding(connection, selected, operator, audit_context)


@transaction.atomic
def _save_binding(connection, selected, operator, audit_context):
    """确认连接仍是刚才查仓用的版本，把绑定和审计一同提交。"""
    current = OverseasWarehouseConnection.objects.select_for_update().filter(pk=connection.pk).first()
    # 和改凭据、停用、删除用同一把行锁。配置已变动时，刚查到的仓不能挂到新账号上。
    if current is None or not current.is_active or current.credential_ciphertext != connection.credential_ciphertext:
        raise ConnectionServiceError("connection_changed", "绑定期间连接已变更，请重新读取仓库。")

    warehouse_code = selected["warehouse_code"]
    existing = OverseasWarehouseBinding.objects.filter(
        connection=current, warehouse_code__iexact=warehouse_code,
    )
    if existing.exists():
        raise _already_bound()
    try:
        with transaction.atomic():
            binding = OverseasWarehouseBinding.objects.create(
                connection=current,
                warehouse_code=warehouse_code,
                warehouse_name=selected["name"],
                site_code=selected["site_code"],
            )
    except IntegrityError as exc:
        # 唯一约束兜底。回滚这次插入后，再核对是不是同一个仓已经被保存。
        if is_unique_constraint_violation(exc) and existing.exists():
            raise _already_bound() from None
        raise

    # 日志只保留连接编号和仓库标识。写日志失败时也撤销绑定，避免没有操作记录。
    create_operation_log(
        operator=operator,
        module="overseas_warehouse",
        action="overseas_warehouse_bindings.create",
        action_name="绑定海外仓仓库",
        target_type="overseas_warehouse_binding",
        target_id=binding.pk,
        target_name=binding.warehouse_name or binding.warehouse_code,
        changes={"connection_id": current.pk, "warehouse_code": binding.warehouse_code},
        audit_context=audit_context,
    )
    return binding


def _already_bound():
    """给重复绑定返回统一提示，前端可以据此刷新已绑定列表。"""
    return ConnectionServiceError("warehouse_already_bound", "该连接已绑定这个仓库。")
