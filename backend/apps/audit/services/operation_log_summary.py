"""
-*- coding: utf-8 -*-
@File  : operation_log_summary.py
@Author: 61ackPink
@Time  : 2026/11/17
@Desc  : 操作日志中文摘要生成规则
"""


FIELD_NAMES = {
    "name": "名称",
    "nickname": "昵称",
    "email": "邮箱",
    "status": "状态",
    "role": "角色",
    "code": "编码",
    "description": "说明",
    "is_active": "状态",
    "is_visible": "菜单可见状态",
    "page_type": "页面类型",
    "parent": "上级目录",
    "route_path": "路由路径",
    "component_key": "组件标识",
    "sort_order": "排序值",
    "page": "所属页面",
}

VALUE_NAMES = {
    "active": "正常",
    "disabled": "停用",
    "pending": "待审核",
    "pending_review": "待审核",
    "rejected": "审核拒绝",
    "approved": "审核通过",
    "directory": "目录",
    "page": "普通页面",
}

CREATE_ACTIONS = {
    "roles.create": "新增了角色",
    "pages.create": "新增了页面",
    "permissions.create": "新增了操作权限",
}

DELETE_ACTIONS = {
    "users.delete": "删除了用户",
    "roles.delete": "删除了角色",
    "pages.delete": "删除了页面",
    "permissions.delete": "删除了操作权限",
    "assets.delete": "删除了图片资源",
}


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

    if result == "failed":
        return _build_failed_summary(
            action=action,
            action_name=action_name,
            target=target,
        )

    if action in CREATE_ACTIONS:
        return f"{CREATE_ACTIONS[action]}{target}"

    if action == "assets.upload":
        return f"上传了图片资源{target}"

    if action in DELETE_ACTIONS:
        return f"{DELETE_ACTIONS[action]}{target}"

    if action == "users.login":
        return f"用户{target}登录了系统"

    if action == "users.logout_all":
        return f"用户{target}退出了全部登录状态"

    if action == "users.password_change":
        return f"用户{target}修改了登录密码"

    if action == "users.review":
        status = _get_after_value(changes.get("status"))
        if status == "active":
            return f"审核通过了用户{target}的注册申请"
        if status == "rejected":
            return f"审核拒绝了用户{target}的注册申请"
        return f"审核了用户{target}的注册申请"

    if action == "roles.authorize":
        return f"配置了角色{target}的页面和操作权限"

    if action == "users.profile_update":
        avatar_summary = _build_avatar_summary(changes)
        if avatar_summary and len(changes) == 1:
            return avatar_summary

    change_summary = _build_change_summary(changes)
    if change_summary:
        return change_summary

    return _build_action_summary(action_name, target)


def _build_failed_summary(*, action, action_name, target):
    """失败日志只描述尝试执行的业务操作，不混入失败原因。"""
    failed_actions = {
        "users.delete": "删除用户",
        "users.update": "修改用户",
        "users.review": "审核用户",
        "roles.update": "修改角色",
        "roles.delete": "删除角色",
        "roles.authorize": "配置角色授权",
        "pages.update": "修改页面",
        "pages.delete": "删除页面",
        "permissions.update": "修改操作权限",
        "permissions.delete": "删除操作权限",
        "assets.delete": "删除图片资源",
    }
    operation = failed_actions.get(action)

    if operation:
        return f"{operation}{target}"

    if action_name == "接口权限拒绝":
        return f"尝试执行操作{_wrap(action)}"

    return f"尝试{action_name.strip()}{target}"


def _build_avatar_summary(changes):
    """返回头像上传、更换或清除的业务描述。"""
    avatar_change = changes.get("avatar")
    if not isinstance(avatar_change, dict):
        return ""

    operation = avatar_change.get("operation")
    return {
        "uploaded": "上传了头像",
        "replaced": "更换了头像",
        "cleared": "清除了头像",
    }.get(operation, "")


def _build_change_summary(changes):
    """完整展示首项字段变化，并概括其余变化。"""
    changed_items = [
        (field, change)
        for field, change in changes.items()
        if isinstance(change, dict)
        and "before" in change
        and "after" in change
        and field not in {"token_version"}
    ]

    if not changed_items:
        return ""

    field, change = changed_items[0]
    field_name = FIELD_NAMES.get(field, field)
    before = _format_value(change.get("before"), field=field)
    after = _format_value(change.get("after"), field=field)
    summary = f"将{field_name}{_wrap(before)}修改为{_wrap(after)}"
    remaining_count = len(changed_items) - 1

    if remaining_count:
        summary += f"，另有 {remaining_count} 项变更"

    return summary


def _build_action_summary(action_name, target):
    """为没有专用规则的动作生成自然语言兜底摘要。"""
    normalized_name = action_name.strip()
    replacements = {
        "创建": "新增了",
        "修改": "修改了",
        "删除": "删除了",
        "上传": "上传了",
        "配置": "配置了",
    }

    for prefix, replacement in replacements.items():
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
        if field == "is_active":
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
