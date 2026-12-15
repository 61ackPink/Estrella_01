"""
-*- coding: utf-8 -*-
@File  : summary_rules.py
@Author: 61ackPink
@Time  : 2026/11/17
@Desc  : 操作日志摘要文案和动作规则配置
"""

# 普通动作直接配置模板；特殊动作通过 handler 交给摘要生成器处理。
# {target} 已包含中文方头括号，对象为空时为空字符串。
ACTION_SUMMARY_RULES = {
    "integration_connections.test": {
        "template": "测试了第三方连接{target}",
        "failed_template": "测试第三方连接{target}",
    },
    "integration_connections.delete": {
        "template": "删除了第三方连接{target}",
        "failed_template": "删除第三方连接{target}",
    },
    "integration_connections.update": {
        "failed_template": "修改第三方连接{target}",
    },
    "integration_connections.create": {
        "template": "新增了第三方连接{target}",
        "failed_template": "新增第三方连接{target}",
    },
    "warehouse.sync_catalog": {
        "template": "同步了连接{target}的仓库清单",
        "failed_template": "同步连接{target}的仓库清单",
    },
    "inventory.product_mapping.create": {
        "template": "为海外仓商品{target}建立了商品关联",
        "failed_template": "尝试为海外仓商品{target}建立商品关联",
    },
    "inventory.product_mapping.update": {
        "failed_template": "尝试修改海外仓商品关联",
    },
    "inventory.product_mapping.delete": {
        "template": "解除了海外仓商品{target}的商品关联",
        "failed_template": "尝试解除海外仓商品关联",
    },
    "inventory.product_mapping.manage": {
        "failed_template": "尝试管理海外仓商品关联",
    },
    "inventory.sync_bundles": {
        "template": "同步了连接{target}的组合关系",
        "failed_template": "同步连接{target}的组合关系",
    },
    "warehouse.catalog.change_status": {
        "failed_template": "修改仓库{target}的启停状态",
    },
    "warehouse.defaults.change": {
        "failed_template": "修改连接{target}的默认仓库",
    },
    "overseas_warehouse_warehouses.change_status": {
        "failed_template": "修改海外仓仓库状态{target}",
    },
    "overseas_warehouse_connections.create": {
        "template": "新增了海外仓连接{target}",
        "failed_template": "新增海外仓连接{target}",
    },
    "overseas_warehouse_connections.update": {
        "failed_template": "修改海外仓连接{target}",
    },
    "overseas_warehouse_connections.delete": {
        "template": "删除了海外仓连接{target}",
        "failed_template": "删除海外仓连接{target}",
    },
    "overseas_warehouse_bindings.create": {
        "template": "绑定了海外仓仓库{target}",
        "failed_template": "绑定海外仓仓库{target}",
    },
    "overseas_warehouse_connections.test": {
        "template": "测试了海外仓连接{target}",
        "failed_template": "测试海外仓连接{target}",
    },
    "overseas_warehouse_connections.sync_warehouses": {
        "template": "同步了海外仓连接{target}的仓库清单",
        "failed_template": "同步海外仓连接{target}的仓库清单",
    },
    "roles.create": {
        "template": "新增了角色{target}",
    },
    "pages.create": {
        "template": "新增了页面{target}",
    },
    "permissions.create": {
        "template": "新增了操作权限{target}",
    },
    "assets.upload": {
        "template": "上传了图片资源{target}",
    },
    "products.create": {
        "template": "新增了商品{target}",
    },
    "product_attachments.create": {
        "template": "新增了商品附件{target}",
        "failed_template": "新增商品附件{target}",
    },
    "product_attachments.access": {
        "template": "访问了商品附件{target}",
        "failed_template": "访问商品附件{target}",
    },
    "product_attachments.update": {
        "failed_template": "修改商品附件{target}",
    },
    "product_attachments.delete": {
        "template": "删除了商品附件{target}",
        "failed_template": "删除商品附件{target}",
    },
    "products.export_excel": {
        "template": "导出了商品 Excel",
        "failed_template": "导出商品 Excel",
    },
    "product_categories.create": {
        "template": "新增了商品分类{target}",
    },
    "product_tags.create": {
        "template": "新增了商品标签{target}",
    },
    "users.delete": {
        "template": "删除了用户{target}",
        "failed_template": "删除用户{target}",
    },
    "roles.delete": {
        "template": "删除了角色{target}",
        "failed_template": "删除角色{target}",
    },
    "pages.delete": {
        "template": "删除了页面{target}",
        "failed_template": "删除页面{target}",
    },
    "permissions.delete": {
        "template": "删除了操作权限{target}",
        "failed_template": "删除操作权限{target}",
    },
    "assets.delete": {
        "template": "删除了图片资源{target}",
        "failed_template": "删除图片资源{target}",
    },
    "product_categories.delete": {
        "template": "删除了商品分类{target}",
        "failed_template": "删除商品分类{target}",
    },
    "product_tags.delete": {
        "template": "删除了商品标签{target}",
        "failed_template": "删除商品标签{target}",
    },
    "products.delete": {
        "template": "删除了商品{target}",
        "failed_template": "删除商品{target}",
    },
    "users.update": {
        "failed_template": "修改用户{target}",
    },
    "roles.update": {
        "failed_template": "修改角色{target}",
    },
    "pages.update": {
        "failed_template": "修改页面{target}",
    },
    "permissions.update": {
        "failed_template": "修改操作权限{target}",
    },
    "product_categories.update": {
        "failed_template": "修改商品分类{target}",
    },
    "product_tags.update": {
        "failed_template": "修改商品标签{target}",
    },
    "products.update": {
        "failed_template": "修改商品{target}",
    },
    "product_images.update": {
        "failed_template": "修改商品图片{target}",
    },
    "products.change_status": {
        "failed_template": "修改商品状态{target}",
    },
    "product_sensitive_info.update": {
        "template": "修改了商品敏感资料{target}",
        "failed_template": "修改商品敏感资料{target}",
    },
    "users.login": {
        "template": "用户{target}登录了系统",
    },
    "users.logout_all": {
        "template": "用户{target}退出了全部登录状态",
    },
    "users.password_change": {
        "template": "用户{target}修改了登录密码",
    },
    "users.review": {
        "handler": "review",
        "failed_template": "审核用户{target}",
    },
    "roles.authorize": {
        "template": "配置了角色{target}的页面和操作权限",
        "failed_template": "配置角色授权{target}",
    },
    "users.profile_update": {
        "handler": "profile_update",
    },
}

FIELD_NAMES = {
    "default_connection_id": "默认账号编号",
    "default_site_code": "默认地区",
    "default_warehouse_code": "默认仓库",
    "warehouse_code": "仓库编码",
    "added_count": "新增数量",
    "created_count": "新增数量",
    "updated_count": "更新数量",
    "deactivated_count": "失效组合数量",
    "unchanged_count": "未变化数量",
    "missing_count": "本次未返回数量",
    "warehouse_count": "同步后开通仓库数",
    "removed_warehouse_count": "本次撤销仓库数",
    "provider_code": "服务商",
    "credentials_configured": "已设置凭据",
    "credentials_replaced": "已替换凭据",
    "authorization_ms": "授权耗时（毫秒）",
    "warehouse_ms": "仓库读取耗时（毫秒）",
    "test_duration_ms": "连接测试耗时（毫秒）",
    "name": "名称",
    "nickname": "昵称",
    "email": "邮箱",
    "status": "状态",
    "role": "角色",
    "code": "编码",
    "description": "说明",
    "is_active": "状态",
    "is_enabled": "仓库启停状态",
    "is_visible": "菜单可见状态",
    "page_type": "页面类型",
    "parent": "上级目录",
    "route_path": "路由路径",
    "component_key": "组件标识",
    "sort_order": "排序值",
    "page": "所属页面",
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
    "export_scope": "导出范围",
    "exported_count": "导出商品数量",
    "exported_fields": "导出字段",
    "includes_sensitive_fields": "是否包含敏感字段",
    "requested_product_count": "请求商品数量",
    "filter_fields": "筛选字段",
    "product_id": "商品编号",
    "connection_id": "第三方连接编号",
    "site_code": "站点编码",
    "product_sku": "海外仓商品 SKU",
    "internal_sku": "内部商品 SKU",
    "source_type": "附件来源",
    "attachment_type": "附件类型",
    "access_type": "附件交付方式",
    "original_filename": "原始文件名",
    "file_size": "文件大小",
    "attempted_source_type": "尝试的附件来源",
    "attempted_attachment_type": "尝试的附件类型",
    "attempted_original_filename": "尝试的原始文件名",
    "attempted_file_size": "尝试的文件大小",
    "has_external_url": "是否提交外部链接",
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
    "selected": "选中商品",
    "filtered": "筛选结果",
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

AVATAR_OPERATION_SUMMARIES = {
    "uploaded": "上传了头像",
    "replaced": "更换了头像",
    "cleared": "清除了头像",
}

IGNORED_CHANGE_FIELDS = {
    "token_version",
}

CHANGE_SUMMARY_TEMPLATE = "将{field}{before}修改为{after}"
MULTI_CHANGE_SUFFIX_TEMPLATE = "，另有 {count} 项变更"
BATCH_SUMMARY_TEMPLATE = (
    "批量{action_name}：共 {total_count} 项，"
    "成功 {success_count} 项，失败 {failed_count} 项"
)

FALLBACK_ACTION_REPLACEMENTS = {
    "创建": "新增了",
    "修改": "修改了",
    "删除": "删除了",
    "上传": "上传了",
    "配置": "配置了",
}
