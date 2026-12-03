"""
-*- coding: utf-8 -*-
@File  : live_stock_service.py
@Author: 61ackPink
@Time  : 2026/12/01
@Desc  : 确认所选仓库可用后读取实时库存
"""

from django.utils import timezone

from apps.overseas_warehouse.exceptions import ConnectionServiceError
from apps.overseas_warehouse.models import DisabledWarehouse
from apps.overseas_warehouse.services.connection_access import (
    build_provider_adapter,
    connection_is_current,
    get_active_connection,
)
from apps.overseas_warehouse.services.warehouse_query_service import get_synced_warehouse


# 元仓已实测能接收每批 100 条。整仓读取最多拉 10 页，控制等待时间和返回体积。
WAREHOUSE_STOCK_BATCH_SIZE = 100
WAREHOUSE_STOCK_MAX_ROWS = 1000


def read_warehouse_stock_page(*, connection_id, warehouse_code, page, page_size):
    """确认仓库归属和启用状态，只读取用户请求的那一页。"""
    connection, adapter, warehouse = resolve_stock_source(connection_id, warehouse_code)
    stock_page = adapter.fetch_stock_page(
        warehouse_code=warehouse_code, site_code=warehouse["site_code"], page=page, page_size=page_size,
    )
    _attach_product_images(adapter, stock_page["results"])
    result = build_verified_stock_result(connection, warehouse, **stock_page)
    # 库存实时变化，点下一页时末页可能已经提前。空仓第一页仍然有效。
    if page > stock_page["total_pages"]:
        raise ConnectionServiceError("stock_page_out_of_range", "库存页码超过当前范围，请返回第一页重查。")
    return result


def read_all_warehouse_stock(*, connection_id, warehouse_code):
    """按元仓的顺序读完所选仓库，全部页都通过校验后才返回。"""
    connection, adapter, warehouse = resolve_stock_source(connection_id, warehouse_code)
    query = {
        "warehouse_code": warehouse_code, "site_code": warehouse["site_code"], "page_size": WAREHOUSE_STOCK_BATCH_SIZE,
    }
    first_page = adapter.fetch_stock_page(page=1, **query)
    count = first_page["count"]
    if count > WAREHOUSE_STOCK_MAX_ROWS:
        raise ConnectionServiceError(
            "stock_full_limit_exceeded", f"该仓库存明细超过 {WAREHOUSE_STOCK_MAX_ROWS} 条，请使用分页查看。",
        )

    results = first_page["results"]
    for page in range(2, first_page["total_pages"] + 1):
        current_page = adapter.fetch_stock_page(page=page, **query)
        # 拉取期间总数变化时，各页可能已对不上。终止本次读取，避免前端拿半份数据做搜索。
        if current_page["count"] != count:
            raise ConnectionServiceError("stock_total_changed", "读取期间库存明细总数已变化，请刷新重试。")
        results.extend(current_page["results"])
    _attach_product_images(adapter, results)
    return build_verified_stock_result(connection, warehouse, count=count, results=results)


def _attach_product_images(adapter, stock_rows):
    """把商品图片按客户 SKU 填到要返回的库存行上。"""
    # 先把这次要返回的库存读齐，再去查图。同一个 SKU 有多条明细时，查到的图片可以共用。
    skus = {row["external_sku"] for row in stock_rows}
    images = adapter.fetch_product_images_by_sku(skus)
    for row in stock_rows:
        row["image_url"] = images.get(row["external_sku"])


def resolve_stock_source(connection_id, warehouse_code):
    """
    核对连接和仓库启用状态，找到本次查库存要用的服务商。

    Args:
        connection_id: 库存页选中的海外仓连接 ID。
        warehouse_code: 该连接下的仓库编码，保留前导零。

    Returns:
        当前连接、服务商适配器和仓库资料。
    """
    connection = get_active_connection(connection_id)
    # 只认当前账号已同步的仓库和站点资料。仓库核对通过后才创建客户端去查库存。
    warehouse = get_synced_warehouse(connection, warehouse_code)
    _require_warehouse_enabled(connection_id, warehouse.warehouse_code)
    return connection, build_provider_adapter(connection), {
        "warehouse_code": warehouse.warehouse_code, "name": warehouse.name, "site_code": warehouse.site_code,
    }


def build_verified_stock_result(connection, warehouse, **stock):
    """
    返回库存前再次核对连接和仓库状态，附上本次读取完成时间。

    Args:
        connection: 开始查询时使用的海外仓连接。
        warehouse: 开始查询时校验过的仓库资料。
        stock: 本次要返回的库存和分页字段。

    Returns:
        带连接 ID、仓库资料和查询时间的库存结果。
    """
    # 如果等库存时有人换密或重新同步，旧清单对应的库存结果要重新查。
    if not connection_is_current(connection, check_warehouse_catalog=True):
        raise ConnectionServiceError("connection_changed", "查询期间连接或仓库清单已变更，请重新选择仓库。")
    _require_warehouse_enabled(connection.pk, warehouse["warehouse_code"])
    return {
        "connection_id": connection.pk,
        "warehouse": warehouse,
        "fetched_at": timezone.localtime().isoformat(),
        **stock,
    }


def _require_warehouse_enabled(connection_id, warehouse_code):
    """按连接分别检查仓库开关，禁用设置不能靠直接调用库存接口绕过。"""
    if DisabledWarehouse.objects.filter(connection_id=connection_id, warehouse_code=warehouse_code.casefold()).exists():
        raise ConnectionServiceError("warehouse_inactive", "该仓库已停用，请选择其他仓库。")
