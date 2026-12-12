"""
-*- coding: utf-8 -*-
@File  : config.py
@Author: 61ackPink
@Time : 2026/12/9 17:23
@Desc : 
"""

# ================== 所有海外仓需要遵循的字段配置，也就是我们的系统字段 ==================
field_config = {
    # 仓库相关的字段
    # 仓库资料
    "warehouse": {
        "warehouse_code": {"type": str},  # 必填，保留前导零
        "name": {"type": str | None, "default": None},  # 仓库名称
        "site_code": {"type": str | None, "default": None},  # 站点编码
    },
    # 库存相关的字段
    "stock": {
        "product_sku": {"type": str},  # 商品 SKU 必填，用于搜索和查商品详情
        "erp_sku": {"type": str | None, "default": None},  # ERP SKU
        "product_name": {"type": str | None, "default": None},  # 商品名称
        "product_name_en": {"type": str | None, "default": None},  # 商品英文名
        "available_quantity": {"type": int | None, "default": None},  # 可用数量
        "prepare_quantity": {"type": int | None, "default": None},  # 在途数量
        "pending_quantity": {"type": int | None, "default": None},  # 待上架数量
        "occupied_quantity": {"type": int | None, "default": None},  # 占用数量
        "image_url": {"type": str | None, "default": None},  # 商品图片
    },
    # 商品详情字段
    "product": {
        "product_sku": {"type": str},  # 商品sku
        "image_url": {"type": str | None, "default": None},  # 商品图片地址
        "product_size": {"type": dict | None, "default": None},  # 商品尺寸
    },

    # 组合字段
    "bundle": {
        "bundle_id": {"type": str},  # 服务商组合记录 ID，必填
        "bundle_name": {"type": str | None, "default": None},  # 组合名称
        "bundle_sku": {"type": str},  # 组合 SKU，必填
        "img_url": {"type": str | None, "default": None},  # 组合图片
        "creator": {"type": str | None, "default": None},  # 创建者
        "create_at": {"type": str | None, "default": None},  # 创建时间
        "update_at": {"type": str | None, "default": None},  # 更新时间
        "status": {"type": int | str | bool | None, "default": None},  # 启用状态
        "items": {"type": list},  # 子商品清单，必填
    },
    # 组合子商品字段
    "bundle_item": {
        "erp_sku": {"type": str | None, "default": None},  # ERP SKU
        "product_sku": {"type": str},  # 商品 SKU，必填
        "product_name": {"type": str | None, "default": None},  # 商品名称
        "status": {"type": int | str | bool | None, "default": None},  # 商品状态
        "required_quantity": {"type": int, "default": 1},  # 每套所需数量
        "img_url": {"type": str | None, "default": None},  # 商品图片
    },
}

# ================== 海外仓服务商功能函数查询配置 ==================
provider_config = {
    # 元仓
    "yc": {
        # 查询仓库清单
        "warehouse": "apps.integrations.warehouse.yc.warehouses.get_warehouses",
        # 查询全部库存
        "stock": "apps.integrations.warehouse.yc.stock.get_stock",
        # 查询全部商品
        "product": "apps.integrations.warehouse.yc.products.get_product_list",
        # 查询组合关系
        "bundle": "apps.integrations.warehouse.yc.bundles.get_bundle_list",
    },
}

# ================== 海外仓缓存配置 ==================
cache_config = {
    # 商品列表缓存
    "product": {
        # 缓存标识前缀
        "prefix": ("integrations", "warehouse", "product"),

        # 缓存有效时间，单位为秒，默认30分钟
        "timeout": 30 * 60,
    },
}
