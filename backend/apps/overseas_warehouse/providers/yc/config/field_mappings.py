"""
-*- coding: utf-8 -*-
@File  : field_mappings.py
@Author: 61ackPink
@Time  : 2026/12/02
@Desc  : 汇总库存和商品详情返回字段对应的元仓原字段
"""

# 左边是 Estrella 返回的字段，右边是元仓原字段。新增字段前先确认它可以对前端公开。
STOCK_TEXT_FIELDS = {
    "external_sku": "customerSku",
    "product_name": "customerSkuName",
}

# 数量字段统一交给库存服务保留精度和空值。
STOCK_QUANTITY_FIELDS = {
    "total_quantity": "inventory",
    "available_quantity": "available",
    # prepare 是头程在途，transfer 是调拨在途，待上架则来自 waitShelf。
    "in_transit_quantity": "prepare",
    "waiting_for_shelf_quantity": "waitShelf",
}

# 库存行的 image_url 由库存服务按 SKU 另行补入，来源是元仓商品列表。
PRODUCT_LIST_IMAGE_FIELDS = {
    "customer_sku": "customerSku",
    "images": "productImages",
}

PRODUCT_DETAIL_FIELDS = {
    "customer_sku": "customerSku",
    "name": "productCnName",
    "images": "productImages",
    "specifications": "productSpecs",
}
# 商品详情优先展示中文名，元仓没填中文名时才取这个字段。
PRODUCT_DETAIL_FALLBACK_NAME_FIELD = "productName"

# productSpecs 外层是商品资料，wmsSpecs 才是仓库测量的数据。
PRODUCT_WAREHOUSE_SPECS_FIELD = "wmsSpecs"

# 仓库测量包含商品和包裹规格，重量字段按元仓原拼写读取。
PRODUCT_SPEC_FIELDS = {
    "length": "length",
    "width": "width",
    "height": "height",
    "weight": "weigh",
    "package_length": "packageLength",
    "package_width": "packageWidth",
    "package_height": "packageHeight",
    "package_weight": "packageWeigh",
}
