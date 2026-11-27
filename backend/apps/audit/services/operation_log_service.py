"""
-*- coding: utf-8 -*-
@File  : operation_log_service.py
@Author: 61ackPink
@Time  : 2026/11/11
@Desc  : 操作日志写入和请求上下文整理
"""

from copy import deepcopy
from uuid import UUID

from apps.audit.models import OperationLog
from apps.audit.services.operation_log_summary import (
    build_operation_log_summary,
)


def _sanitize_value(value):
    """递归移除操作日志中的敏感字段值。"""
    if isinstance(value, dict):
        sanitized = {}

        for key, item in value.items():
            normalized_key = (
                str(key).strip().lower().replace("-", "_")
            )
            key_parts = set(normalized_key.split("_"))
            is_sensitive = (
                "password" in key_parts
                or "secret" in key_parts
                or normalized_key == "authorization"
                or normalized_key == "key"
                or normalized_key.endswith("_key")
                or normalized_key == "token"
                or normalized_key.endswith("_token")
            )

            if is_sensitive:
                sanitized[key] = "***"
            else:
                sanitized[key] = _sanitize_value(item)

        return sanitized

    if isinstance(value, list):
        return [
            _sanitize_value(item)
            for item in value
        ]

    return value


def _normalize_batch_id(value):
    """只接收标准 UUID v4，并返回统一的小写字符串。"""
    raw_value = str(value or "").strip()[:100]

    if not raw_value:
        return None

    try:
        parsed_value = UUID(raw_value)
    except (ValueError, AttributeError, TypeError):
        return None

    # UUID() 也能解析无连字符或带大括号的写法；批次请求头只接受
    # 标准 36 位格式，避免同一个编号出现多种文本表示。
    if (
        parsed_value.version != 4
        or str(parsed_value) != raw_value.lower()
    ):
        return None

    return str(parsed_value)


def build_audit_context(request):
    """从请求中提取写入日志需要的安全上下文。"""
    request_meta = getattr(request, "META", {})
    ip_address = request_meta.get("REMOTE_ADDR")

    return {
        "ip_address": ip_address or None,
        "request_method": getattr(request, "method", ""),
        "request_path": getattr(request, "path", ""),
        "request_id": request_meta.get(
            "HTTP_X_REQUEST_ID",
            "",
        )[:100],
        # batch_id 只负责关联同一批单项请求，不代替每次请求自己的 request_id。
        "batch_id": _normalize_batch_id(
            request_meta.get("HTTP_X_BATCH_ID"),
        ),
    }


def create_operation_log(
    *,
    operator,
    module,
    action,
    action_name,
    target_type="",
    target_id="",
    target_name="",
    changes=None,
    result=OperationLog.Result.SUCCESS,
    failure_code="",
    failure_message="",
    audit_context=None,
):
    """创建一条经过脱敏的操作日志。"""
    audit_context = audit_context or {}
    role_name = ""

    if operator and operator.role_id:
        role = getattr(operator, "role", None)
        role_name = role.name if role else ""

    safe_changes = _sanitize_value(
        deepcopy(changes or {}),
    )
    summary = build_operation_log_summary(
        action=action,
        action_name=action_name,
        target_name=target_name,
        changes=safe_changes,
        result=result,
    )

    return OperationLog.objects.create(
        operator=operator,
        operator_id_snapshot=(
            str(operator.pk)
            if operator
            else ""
        ),
        operator_username=(
            operator.username
            if operator
            else ""
        ),
        operator_nickname=(
            operator.nickname
            if operator
            else ""
        ),
        operator_role_name=role_name,
        module=module.strip().lower(),
        action=action.strip().lower(),
        action_name=action_name.strip(),
        target_type=target_type.strip().lower(),
        target_id=str(target_id) if target_id != "" else "",
        target_name=str(target_name).strip(),
        summary=summary.strip(),
        changes=safe_changes,
        result=result,
        failure_code=failure_code.strip(),
        failure_message=failure_message.strip(),
        ip_address=audit_context.get("ip_address"),
        request_method=audit_context.get(
            "request_method",
            "",
        )[:10].upper(),
        request_path=audit_context.get(
            "request_path",
            "",
        )[:500],
        batch_id=audit_context.get("batch_id") or None,
        request_id=audit_context.get(
            "request_id",
            "",
        )[:100],
    )
