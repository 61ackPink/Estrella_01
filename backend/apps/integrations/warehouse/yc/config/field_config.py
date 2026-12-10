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
        "product_sku": "customerSku",
        "product_name": "customerSkuName",  # 商品名称
        "available_quantity": "available",  # 可用库存
        "prepare_quantity": "prepare",  # 在途库存
        "pending_quantity": "waitShelf",  # 待上架
        "occupied_quantity": "occupy",  # 锁定库存
    },
}
