"""
-*- coding: utf-8 -*-
@File  : operation_log_presentation.py
@Author: 61ackPink
@Time  : 2026/11/11
@Desc  : 操作日志前端展示结构
"""

FIELD_NAMES = {
    "name": "名称",
    "nickname": "昵称",
    "email": "邮箱",
    "status": "状态",
    "role": "角色",
    "code": "编码",
    "is_active": "启用状态",
    "is_enabled": "仓库启停状态",
    "provider_code": "服务商",
    "credentials_configured": "已设置凭据",
    "added_count": "新增数量",
    "created_count": "新增数量",
    "updated_count": "更新数量",
    "deactivated_count": "失效组合数量",
    "sync_mode": "同步方式",
    "start_date": "同步开始日期",
    "end_date": "同步结束日期",
    "unchanged_count": "未变化数量",
    "missing_count": "本次未返回数量",
    "is_visible": "菜单可见状态",
    "page_type": "页面类型",
    "parent": "上级目录",
    "route_path": "路由路径",
    "component_key": "组件标识",
    "sort_order": "排序值",
    "page": "所属页面",
    "description": "说明",
    "avatar": "头像",
    "review_reason": "审核原因",
    "pages": "页面授权",
    "permissions": "操作权限授权",
    "attempted": "尝试提交的数据",
    "required_permission": "所需权限",
    "active_sessions": "登录状态",
    "token_version": "登录凭证版本",
    "image_format": "图片格式",
    "file_size": "文件大小",
    "width": "图片宽度",
    "height": "图片高度",
    "image_asset": "图片资源",
    "category": "商品分类",
    "tag": "商品标签",
    "product": "商品",
    "product_attachment": "商品附件",
    "categories": "商品分类",
    "tags": "商品标签",
    "sku": "内部 SKU",
    "name_zh": "中文名称",
    "name_en": "英文名称",
    "description_zh": "中文描述",
    "description_en": "英文描述",
    "length_cm": "长度",
    "width_cm": "宽度",
    "height_cm": "高度",
    "weight_g": "重量",
    "attempted_fields": "尝试修改的字段",
    "images": "商品图片",
    "attempted_image_count": "尝试关联图片数量",
    "attempted_status": "尝试修改的状态",
    "missing_fields": "缺少的必填资料",
    "changed_sensitive_fields": "已修改的敏感字段",
    "affected_product_count": "受影响商品数量",
    "product_id": "商品编号",
    "connection_id": "第三方连接编号",
    "site_code": "站点编码",
    "product_sku": "海外仓商品 SKU",
    "internal_sku": "内部商品 SKU",
    "source_type": "附件来源",
    "attachment_type": "附件类型",
    "access_type": "附件交付方式",
    "notes_changed": "附件备注是否修改",
    "has_unsupported_fields": "是否提交不支持字段",
}

VALUE_NAMES = {
    "draft": "草稿",
    "active": "正常",
    "disabled": "停用",
    "pending": "待审核",
    "pending_review": "待审核",
    "rejected": "审核拒绝",
    "approved": "审核通过",
    "file": "实际文件",
    "external_url": "外部链接",
    "signed_url": "短期签名地址",
    "local_file": "受保护本地文件流",
    "product_images": "商品套图",
    "design_source": "设计源文件",
    "manual": "产品说明书",
    "test_report": "检测报告",
    "other": "其他资料",
    "directory": "目录",
    "page": "普通页面",
}

TARGET_MODULE_NAMES = {
    "user": "用户管理",
    "role": "角色管理",
    "page": "页面管理",
    "permission": "权限管理",
    "image_asset": "图片资源",
    "product_category": "商品分类",
    "product_tag": "商品标签",
    "product": "商品管理",
    "product_attachment": "商品管理",
    "warehouse": "仓库管理",
}

MODULE_NAMES = {
    "users": "用户管理",
    "rbac": "权限管理",
    "audit": "操作日志",
    "dashboard": "仪表盘",
    "assets": "图片资源",
    "products": "商品管理",
    "integrations": "第三方数据集成",
    "warehouse": "仓库管理",
    "inventory": "库存",
    "overseas_warehouse": "海外仓接入",
}


def get_operation_log_module_name(operation_log):
    """返回日志所属的业务展示模块名称。"""
    return (
            TARGET_MODULE_NAMES.get(operation_log.target_type)
            or MODULE_NAMES.get(operation_log.module)
            or operation_log.module
            or "未分类"
    )


def build_operation_log_presentation(operation_log):
    """生成供前端拼接和语义化高亮的结构化数据。"""
    return {
        "template": _get_template(operation_log),
        "operator": {
            "id": operation_log.operator_id_snapshot,
            "username": operation_log.operator_username,
            "nickname": operation_log.operator_nickname,
            "display_name": (
                    operation_log.operator_nickname
                    or operation_log.operator_username
                    or "未知用户"
            ),
            "role_name": operation_log.operator_role_name,
        },
        "action": {
            "code": operation_log.action,
            "name": operation_log.action_name,
        },
        "target": {
            "type": operation_log.target_type,
            "id": operation_log.target_id,
            "name": operation_log.target_name,
        },
        "changes": _build_changes(operation_log.changes),
        "result": operation_log.result,
        "failure": (
            {
                "code": operation_log.failure_code,
                "message": operation_log.failure_message,
            }
            if operation_log.result == "failed"
            else None
        ),
    }


def _get_template(operation_log):
    """返回稳定的前端展示模板编码。"""
    if operation_log.result == "failed":
        return "audit.operation.failed"

    action_suffix = operation_log.action.rsplit(".", 1)[-1]

    if action_suffix == "create":
        return "audit.operation.created"

    if action_suffix == "delete":
        return "audit.operation.deleted"

    if _has_before_after_change(operation_log.changes):
        return "audit.operation.changed"

    return "audit.operation.succeeded"


def _has_before_after_change(changes):
    """判断日志中是否包含字段前后变化。"""
    if not isinstance(changes, dict):
        return False

    return any(
        isinstance(change, dict)
        and "before" in change
        and "after" in change
        for change in changes.values()
    )


def _build_changes(changes):
    """把不同业务日志的 changes 统一为字段数组。"""
    if not isinstance(changes, dict):
        return []

    result = []

    for field, change in changes.items():
        item = {
            "field": field,
            "label": FIELD_NAMES.get(field, field),
        }

        if isinstance(change, dict) and (
                "before" in change or "after" in change
        ):
            item["before"] = _build_value(change.get("before"))
            item["after"] = _build_value(change.get("after"))

            extra = {
                key: value
                for key, value in change.items()
                if key not in {"before", "after"}
            }

            if extra:
                item["extra"] = extra
        else:
            item["value"] = change

        result.append(item)

    return result


def _build_value(value):
    """同时返回原始值和用于展示的简短标签。"""
    return {
        "value": value,
        "label": _get_value_label(value),
    }


def _get_value_label(value):
    """生成常见值的中文展示标签。"""
    if value is None or value == "":
        return "无"

    if isinstance(value, bool):
        return "是" if value else "否"

    if isinstance(value, dict):
        return str(
            value.get("name")
            or value.get("username")
            or value.get("code")
            or value.get("id")
            or "详情"
        )

    if isinstance(value, list):
        return f"{len(value)} 项"

    return VALUE_NAMES.get(str(value), str(value))
