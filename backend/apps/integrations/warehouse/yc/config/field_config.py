"""
-*- coding: utf-8 -*-
@File  : field_config.py
@Author: 61ackPink
@Time : 2026/12/9 17:06
@Desc : 映射元仓的字段到我们系统的字段
"""

# ====================
# 当前配置中的 key 都要与 warehouse/config/field_config中的 key 一致
# value 要与 对应的ERP api 返回的字段一致
# 比如 系统规定的仓库编码是 warehouse_code，而元仓的api返回的仓库编码字段是 code
# 那么 warehouse = code
# ====================


all_field = {
    # 仓库资料
    "warehouse": {
        "warehouse_code": "code",  # 仓库编码
        "name": "name",  # 仓库名称
        "site_code": "siteCode",  # 站点编码
    },
    # 库存明细
    "stock": {
        "erp_sku": "ownerCode",  # 客户 SKU
        "product_sku": "customerSku",   # 商品sku
        "product_name": "customerSkuName",  # 商品名称
        "available_quantity": "available",  # 可用库存
        "prepare_quantity": "prepare",  # 在途库存
        "pending_quantity": "waitShelf",  # 待上架
        "occupied_quantity": "occupy",  # 锁定库存
    },
    # 商品
    "product": {
        "product_sku": "customerSku",  # 商品SKU
        "image_url": "productImages",  # 商品图片
        "product_size": "productSpecs",  # 商品尺寸
    },
    # 组合
    "bundle": {
        "bundle_id": "id",  # 元仓组合记录 ID
        "bundle_name": "originSkuName",  # 组合名称
        "bundle_sku": "originSku",  # 组合sku
        "img_url": "imageUrls",  # 组合图片
        "creator": "creator",  # 创建者
        "create_at": "createdAt",   # 创建时间
        "update_at": "updatedAt",   # 更新时间
        "status": "status",  # 状态：是否启用
        "items": "mapItemList", # 子商品
    },
    # 子商品
    "bundle_item": {
        "erp_sku": "productSku",    # 客户sku
        "product_sku": "customerSku",   # 商品sku
        "product_name": "productName",  # 商品名称
        "status": "productStatus", # 商品状态
        "required_quantity": "quantity", # 所需数量
        "img_url": "imageUrl",  # 商品图片
    }
}


def map_fields(row: dict, *, fields: dict, source_fields: dict) -> dict:
    """按字段配置取值，支持点分路径，并处理缺失字段。"""
    result = {}

    for field_name, rule in fields.items():
        # 1. 从原始记录开始，按路径逐层取值。
        source_path = source_fields.get(field_name)
        value = None

        if source_path is not None:
            value = row
            for key in source_path.split("."):
                if not isinstance(value, dict):
                    value = None
                    break
                value = value.get(key)

        # 2. 路径取不到值时使用默认值。没有默认值的字段必填。
        #    只检查 None，所以元仓返回的 0 和 False 会原样保留。
        if value is None:
            if "default" not in rule:
                raise ValueError(f"缺少必填字段 {field_name}。")
            value = rule["default"]

        # 3. 用系统字段名写入结果。
        result[field_name] = value

    return result
