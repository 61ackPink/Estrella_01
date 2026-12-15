"""
-*- coding: utf-8 -*-
@File  : initial_permissions.py
@Author: 61ackPink
@Time  : 2026/12/8
@Desc  : 定义初始化时登记的页面和操作权限
"""

from apps.rbac.models import Page

# 父页面写在子页面前。页面权限放在所属页面下，独立权限放在业务组的 standalone_permissions 中。
# audit_denial 为 True 时，写接口因该权限被拒绝会记录操作日志。
INITIAL_PERMISSIONS = {
    # 系统权限和后台管理页面。
    "system": {
        "pages": {
            "system": {
                "parent_code": None,
                "name": "系统管理",
                "page_type": Page.Type.DIRECTORY,
                "route_path": "/settings",
                "icon": "setting",
                "component_key": None,
                "sort_order": 2,
                "is_visible": True,
                "is_active": True,
            },
            "system_user": {
                "parent_code": "system",
                "name": "用户管理",
                "route_path": "/admin/users",
                "icon": "user",
                "component_key": "user-management",
                "sort_order": 1,
                "permissions": {
                    "users.view": {
                        "name": "查看用户",
                        "description": "查看用户列表。",
                    },
                    "users.review": {
                        "audit_denial": True,
                        "name": "审核用户",
                        "description": "审核用户的注册申请。",
                    },
                    "users.update": {
                        "audit_denial": True,
                        "name": "修改用户",
                        "description": "修改用户的状态和角色。",
                    },
                    "users.delete": {
                        "audit_denial": True,
                        "name": "删除用户",
                        "description": "删除待审核或审核拒绝的用户。",
                    },
                },
            },
            "system_role": {
                "parent_code": "system",
                "name": "角色管理",
                "route_path": "/admin/roles",
                "icon": "role",
                "component_key": "role-management",
                "sort_order": 2,
                "permissions": {
                    "roles.view": {
                        "name": "查看角色",
                        "description": "查看角色列表和角色详情。",
                    },
                    "roles.create": {
                        "audit_denial": True,
                        "name": "创建角色",
                        "description": "创建新的角色。",
                    },
                    "roles.update": {
                        "audit_denial": True,
                        "name": "修改角色",
                        "description": "修改角色信息和启用状态。",
                    },
                    "roles.delete": {
                        "audit_denial": True,
                        "name": "删除角色",
                        "description": "删除没有被用户使用的角色。",
                    },
                    "roles.authorize": {
                        "audit_denial": True,
                        "name": "配置角色授权",
                        "description": "查看和保存角色的页面及操作权限。",
                    },
                },
            },
            "system_page": {
                "parent_code": "system",
                "name": "页面管理",
                "route_path": "/admin/pages",
                "icon": "page",
                "component_key": "page-management",
                "sort_order": 3,
                "permissions": {
                    "pages.view": {
                        "name": "查看页面",
                        "description": "查看页面列表、详情和页面树。",
                    },
                    "pages.create": {
                        "audit_denial": True,
                        "name": "创建页面",
                        "description": "创建目录或普通页面。",
                    },
                    "pages.update": {
                        "audit_denial": True,
                        "name": "修改页面",
                        "description": "修改页面信息和层级关系。",
                    },
                    "pages.delete": {
                        "audit_denial": True,
                        "name": "删除页面",
                        "description": "删除没有被使用的页面。",
                    },
                },
            },
            "system_permission": {
                "parent_code": "system",
                "name": "操作权限管理",
                "route_path": "/admin/permissions",
                "icon": "shield-lock",
                "component_key": "permission-management",
                "sort_order": 4,
                "permissions": {
                    "permissions.view": {
                        "name": "查看操作权限",
                        "description": "查看操作权限列表和详情。",
                    },
                    "permissions.create": {
                        "audit_denial": True,
                        "name": "创建操作权限",
                        "description": "创建新的操作权限。",
                    },
                    "permissions.update": {
                        "audit_denial": True,
                        "name": "修改操作权限",
                        "description": "修改操作权限信息和启用状态。",
                    },
                    "permissions.delete": {
                        "audit_denial": True,
                        "name": "删除操作权限",
                        "description": "删除没有分配给角色的操作权限。",
                    },
                },
            },
            "system_audit": {
                "parent_code": "system",
                "name": "操作日志",
                "route_path": "/admin/audit-logs",
                "icon": "file-text",
                "component_key": "audit-log-management",
                "sort_order": 5,
                "permissions": {
                    "audit_logs.view": {
                        "name": "查看操作日志",
                        "description": "查看系统操作日志列表和详情。",
                    },
                },
            },
        },
    },

    # 商品权限和商品、分类标签、图片资源页面。
    "products": {
        "pages": {
            "products": {
                "parent_code": None,
                "name": "商品管理",
                "page_type": Page.Type.DIRECTORY,
                "route_path": "/products",
                "icon": "product",
                "component_key": None,
                "sort_order": 1,
                "is_visible": True,
                "is_active": True,
            },
            "products_master": {
                "parent_code": "products",
                "name": "商品主档",
                "route_path": "/products/master",
                "icon": "box-seam",
                "component_key": "product-management",
                "sort_order": 1,
                # 商品主档前端仍在开发，完成后再开放菜单。
                "is_visible": False,
                "permissions": {
                    "products.view": {
                        "name": "查看商品",
                        "description": "查看商品、分类和标签。",
                    },
                    "products.create": {
                        "audit_denial": True,
                        "name": "创建商品",
                        "description": "创建商品草稿并维护初始分类和标签。",
                    },
                    "products.update": {
                        "audit_denial": True,
                        "name": "修改商品",
                        "description": "修改商品普通字段、分类、标签和图片关系。",
                    },
                    "products.change_status": {
                        "audit_denial": True,
                        "name": "修改商品状态",
                        "description": "启用、停用或重新启用商品。",
                    },
                    "products.delete": {
                        "audit_denial": True,
                        "name": "删除商品",
                        "description": "删除没有受保护业务关联的商品。",
                    },
                    "products.view_sensitive": {
                        "name": "查看商品敏感资料",
                        "description": "查看商品采购成本、参考售价和采购信息。",
                    },
                    "products.update_sensitive": {
                        "audit_denial": True,
                        "name": "修改商品敏感资料",
                        "description": "修改商品采购成本、参考售价和采购信息。",
                    },
                    "products.import_excel": {
                        "name": "导入商品 Excel",
                        "description": "下载商品模板并执行商品 Excel 导入。",
                    },
                    "products.export_excel": {
                        "audit_denial": True,
                        "name": "导出商品 Excel",
                        "description": "按授权范围导出商品 Excel。",
                    },
                    "products.view_attachments": {
                        "name": "查看商品附件",
                        "description": "查看商品附件元数据。",
                    },
                    "products.access_attachments": {
                        "audit_denial": True,
                        "name": "访问商品附件",
                        "description": "下载私有附件或打开外部下载链接。",
                    },
                    "products.manage_attachments": {
                        "audit_denial": True,
                        "name": "管理商品附件",
                        "description": "上传、修改和删除商品附件。",
                    },
                },
            },
            "products_taxonomy": {
                "parent_code": "products",
                "name": "分类与标签",
                "route_path": "/products/taxonomy",
                "icon": "tags",
                "component_key": "product-taxonomy-management",
                "sort_order": 2,
                # 分类与标签前端尚未开发，只预留页面和权限数据。
                "is_visible": False,
                "permissions": {
                    "products_taxonomy.view": {
                        "name": "查看商品分类和标签",
                        "description": "查看商品分类和标签列表及详情。",
                    },
                    "products.manage_taxonomy": {
                        "audit_denial": True,
                        "name": "管理商品分类和标签",
                        "description": "创建、修改和删除商品分类与标签。",
                    },
                },
            },
            "products_asset": {
                "parent_code": "products",
                "name": "图片资源",
                "route_path": "/products/assets",
                "icon": "image",
                "component_key": "asset-management",
                "sort_order": 3,
                # 图片资源前端已经交付，初始化数据必须与当前实际菜单状态一致。
                "is_visible": True,
                "permissions": {
                    "assets.view": {
                        "name": "查看图片资源",
                        "description": "查看图片资源列表和详情。",
                    },
                    "assets.upload": {
                        "audit_denial": True,
                        "name": "上传图片资源",
                        "description": "上传公共业务图片。",
                    },
                    "assets.delete": {
                        "audit_denial": True,
                        "name": "删除图片资源",
                        "description": "删除没有被业务引用的图片资源。",
                    },
                },
            },
        },
    },

    # 旧版页面保留记录，停止在侧栏显示。
    "overseas_warehouse_legacy": {
        "pages": {
            "overseas_warehouse": {
                "parent_code": None,
                "name": "海外仓",
                "page_type": Page.Type.DIRECTORY,
                "route_path": "/overseas-warehouse",
                "icon": "box-seam",
                "component_key": None,
                "sort_order": 3,
                "is_visible": False,
            },
        },
    },

    # 第三方数据集成权限。
    "integrations": {
        "preserve_menu_visibility": True,
        "pages": {
            "integrations_connection": {
                "parent_code": None,
                "name": "第三方连接管理",
                "page_type": Page.Type.PAGE,
                "route_path": "/integrations/connections",
                "icon": "gear",
                "component_key": "integration-connections",
                "sort_order": 3,
                "is_visible": True,
                "permissions": {
                    "integrations.connection.create": {
                        "audit_denial": True,
                        "name": "新增第三方连接",
                        "description": "允许创建第三方连接并保存 API 凭据。",
                    },
                    "integrations.connection.view": {
                        "name": "查看第三方连接",
                        "description": "允许查看第三方连接列表及公开信息。",
                    },
                    "integrations.connection.update": {
                        "audit_denial": True,
                        "name": "修改第三方连接",
                        "description": "允许修改第三方连接的名称和启停状态。",
                    },
                    "integrations.connection.credentials": {
                        "audit_denial": True,
                        "name": "修改第三方连接凭据",
                        "description": "允许更新第三方连接的 API 凭据及网页登录凭据。",
                    },
                    "integrations.connection.delete": {
                        "audit_denial": True,
                        "name": "删除第三方连接",
                        "description": "允许删除没有关联仓库的第三方连接。",
                    },
                    "integrations.connection.test": {
                        "audit_denial": True,
                        "name": "测试第三方连接",
                        "description": "允许验证第三方连接已保存的凭据。",
                    },
                },
            },
        },
    },

    # 仓库目录和连接管理面板使用的仓库操作权限。
    "warehouse": {
        "preserve_menu_visibility": True,
        "pages": {
            "warehouse": {
                "parent_code": None,
                "name": "仓库",
                "page_type": Page.Type.DIRECTORY,
                "route_path": "/warehouse",
                "icon": "box-seam",
                "component_key": None,
                "sort_order": 4,
                "is_visible": True,
            },
        },
        "standalone_permissions": {
            "catalog.view": {
                "name": "查看仓库清单",
                "description": "允许查看连接下已同步的仓库及其启停状态。",
            },
            "catalog.sync": {
                "audit_denial": True,
                "name": "同步仓库清单",
                "description": "允许获取服务商仓库清单并同步到本地。",
            },
            "catalog.change_status": {
                "audit_denial": True,
                "name": "修改仓库启停状态",
                "description": "允许启用或停用已同步的本地仓库。",
            },
            "defaults.change": {
                "audit_denial": True,
                "name": "修改默认仓库",
                "description": "允许设置、更换和清除第三方连接的默认仓库。",
            },
        },
    },

    # 库存查询和组合查询。
    "inventory": {
        "preserve_menu_visibility": True,
        "pages": {
            "inventory_stock": {
                "parent_code": "warehouse",
                "name": "库存查询",
                "page_type": Page.Type.PAGE,
                "route_path": "/inventory/stock",
                "icon": "box-seam",
                "component_key": "inventory-query",
                "sort_order": 4,
                "is_visible": True,
                "permissions": {
                    "inventory.stock.view": {
                        "name": "查看库存",
                        "description": "查看已启用仓库的实时库存。",
                    },
                    # 建立、修改和解除商品关联共用管理权限，查看库存不自动获得此权限。
                    "inventory.product_mapping.manage": {
                        "audit_denial": True,
                        "name": "商品关联管理",
                        "description": "允许建立、修改和解除海外仓商品与内部商品主档的关联。",
                    },
                },
            },
            "inventory_bundles": {
                "parent_code": "warehouse",
                "name": "组合查询",
                "page_type": Page.Type.PAGE,
                "route_path": "/inventory/bundles",
                "icon": "box-seam",
                "component_key": "inventory-bundle-query",
                "sort_order": 5,
                "is_visible": True,
                "permissions": {
                    "inventory.bundles.view": {
                        "name": "查看组合",
                        "description": "查看组合列表、可组套数和子件库存详情。",
                    },
                    "inventory.bundles.sync": {
                        "audit_denial": True,
                        "name": "同步组合关系",
                        "description": "允许采集第三方连接的组合关系并同步到本地。",
                    },
                },
            },
        },
    },
}


def iter_initial_permissions():
    """依次交出页面编码、权限编码和权限配置。"""
    for module_code, group in INITIAL_PERMISSIONS.items():
        for page_code, page_config in group.get("pages", {}).items():
            for code, config in page_config.get("permissions", {}).items():
                yield page_code, code, config

        for code, config in group.get("standalone_permissions", {}).items():
            yield None, f"{module_code}.{code}", config


AUDIT_DENIAL_PERMISSION_CODES = frozenset(
    code for _, code, config in iter_initial_permissions() if config.get("audit_denial")
)
