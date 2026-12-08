"""
-*- coding: utf-8 -*-
@File  : operation_log_summary.py
@Author: 61ackPink
@Time  : 2026/11/17
@Desc  : 操作日志中文摘要生成规则
"""

from apps.audit.config import (
    ACTION_SUMMARY_RULES,
    AVATAR_OPERATION_SUMMARIES,
    BATCH_SUMMARY_TEMPLATE,
    CHANGE_SUMMARY_TEMPLATE,
    FALLBACK_ACTION_REPLACEMENTS,
    FIELD_NAMES,
    IGNORED_CHANGE_FIELDS,
    MULTI_CHANGE_SUFFIX_TEMPLATE,
    VALUE_NAMES,
)


def build_operation_log_batch_summary(
    *,
    action_name,
    total_count,
    success_count,
    failed_count,
):
    """生成批次顶层记录使用的中文摘要。"""
    return BATCH_SUMMARY_TEMPLATE.format(
        action_name=action_name.strip(),
        total_count=total_count,
        success_count=success_count,
        failed_count=failed_count,
    )


def build_operation_log_summary(
    *,
    action,
    action_name,
    target_name="",
    changes=None,
    result="success",
):
    """根据操作发生时的数据生成并返回持久化中文摘要。"""
    changes = changes if isinstance(changes, dict) else {}
    target = _wrap(target_name) if target_name else ""

    rule = ACTION_SUMMARY_RULES.get(action, {})

    if result == "failed":
        return _build_failed_summary(
            action=action,
            action_name=action_name,
            target=target,
            rule=rule,
        )

    special_summary = _build_special_summary(
        handler=rule.get("handler"),
        target=target,
        changes=changes,
    )
    if special_summary:
        return special_summary

    template = rule.get("template")
    if template:
        return template.format(target=target)

    change_summary = _build_change_summary(changes)
    if change_summary:
        return change_summary

    return _build_action_summary(action_name, target)


def _build_failed_summary(*, action, action_name, target, rule):
    """失败日志只描述尝试执行的业务操作，不混入失败原因。"""
    failed_template = rule.get("failed_template")
    if failed_template:
        return failed_template.format(target=target)

    if action_name == "接口权限拒绝":
        return f"尝试执行操作{_wrap(action)}"

    return f"尝试{action_name.strip()}{target}"


def _build_special_summary(*, handler, target, changes):
    """执行配置中声明的少量特殊业务摘要规则。"""
    if handler == "review":
        status = _get_after_value(changes.get("status"))
        if status == "active":
            return f"审核通过了用户{target}的注册申请"
        if status == "rejected":
            return f"审核拒绝了用户{target}的注册申请"
        return f"审核了用户{target}的注册申请"

    if handler == "profile_update":
        avatar_summary = _build_avatar_summary(changes)
        if avatar_summary and len(changes) == 1:
            return avatar_summary

    return ""


def _build_avatar_summary(changes):
    """返回头像上传、更换或清除的业务描述。"""
    avatar_change = changes.get("avatar")
    if not isinstance(avatar_change, dict):
        return ""

    operation = avatar_change.get("operation")
    return AVATAR_OPERATION_SUMMARIES.get(operation, "")


def _build_change_summary(changes):
    """完整展示首项字段变化，并概括其余变化。"""
    changed_items = [
        (field, change)
        for field, change in changes.items()
        if isinstance(change, dict)
        and "before" in change
        and "after" in change
        and field not in IGNORED_CHANGE_FIELDS
    ]

    if not changed_items:
        return ""

    field, change = changed_items[0]
    field_name = FIELD_NAMES.get(field, field)
    before = _format_value(change.get("before"), field=field)
    after = _format_value(change.get("after"), field=field)
    summary = CHANGE_SUMMARY_TEMPLATE.format(
        field=field_name,
        before=_wrap(before),
        after=_wrap(after),
    )
    remaining_count = len(changed_items) - 1

    if remaining_count:
        summary += MULTI_CHANGE_SUFFIX_TEMPLATE.format(
            count=remaining_count,
        )

    return summary


def _build_action_summary(action_name, target):
    """为没有专用规则的动作生成自然语言兜底摘要。"""
    normalized_name = action_name.strip()
    for prefix, replacement in FALLBACK_ACTION_REPLACEMENTS.items():
        if normalized_name.startswith(prefix):
            normalized_name = replacement + normalized_name[len(prefix):]
            break

    return f"{normalized_name}{target}"


def _get_after_value(change):
    """安全获取变化后的原始值。"""
    return change.get("after") if isinstance(change, dict) else None


def _format_value(value, *, field):
    """把字段快照转换为适合摘要展示的业务文本。"""
    if value is None or value == "":
        return "无"

    if isinstance(value, bool):
        if field in {"is_active", "is_enabled"}:
            return "启用" if value else "停用"
        return "是" if value else "否"

    if isinstance(value, dict):
        return str(
            value.get("name")
            or value.get("username")
            or value.get("code")
            or value.get("id")
            or "无"
        )

    if isinstance(value, list):
        return f"{len(value)} 项"

    return VALUE_NAMES.get(str(value), str(value))


def _wrap(value):
    """统一使用中文方头括号包裹对象和值。"""
    return f"【{value}】"
