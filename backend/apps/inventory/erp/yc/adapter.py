"""
-*- coding: utf-8 -*-
@File  : adapter.py
@Author: 61ackPink
@Time  : 2026/11/28
@Desc  : 把元仓仓库和库存转换成库存模块的统一字段
"""

import json
from dataclasses import replace
from decimal import Decimal, InvalidOperation
from hashlib import sha256

from apps.inventory.erp.errors import ERPConnectionError
from apps.inventory.erp.stock import StockPage, StockRecord
from apps.inventory.erp.warehouse import WarehouseRecord

from .client import STOCK_PATH, WAREHOUSE_PATH, YuanCangClient, invalid_response
from .config import load_config, warehouse_refresh_enabled
from .products import first_image_url, get_product_detail, get_stock_images


MAX_STOCK_PAGE_SIZE = 100
# 整仓刷新先限制在 100 页，避免一次读取占用太多时间和内存。
MAX_WAREHOUSE_PAGES = 100


def _required_code(value):
    if not isinstance(value, str) or not value.strip() or len(value.strip()) > 100 or not value.isprintable():
        raise invalid_response()
    return value.strip()


class YuanCangAdapter:
    """只跟元仓打交道，库存页面不需要认识元仓的字段和错误码。"""

    def __init__(self, credential_profile):
        self.config = load_config(credential_profile)
        self.client = YuanCangClient(self.config)

    @property
    def account_fingerprint(self):
        return self.config.account_fingerprint

    def check_connection(self):
        # 连接测试只检查账号是否可访问仓库列表，返回条数供现有接口使用。
        return len(self._read_warehouse_items())

    def list_warehouses(self) -> tuple[WarehouseRecord, ...]:
        """给仓库同步用的清单。发现坏行时整份报错，避免后续误判为仓库消失。"""
        records = []
        seen_codes = set()
        for item in self._read_warehouse_items():
            code = _required_code(item.get("code"))
            site_code = _required_code(item.get("siteCode"))
            name = item.get("name")
            if name is not None and not isinstance(name, str):
                raise invalid_response()
            # 同一账号下仓库编码要唯一。比较时忽略大小写，返回时保留原编码和前导零。
            key = code.casefold()
            if key in seen_codes:
                raise invalid_response()
            seen_codes.add(key)
            records.append(WarehouseRecord(warehouse_code=code, site_code=site_code, name=(name or "").strip()))
        return tuple(records)

    def _read_warehouse_items(self):
        response = self.client.post(WAREHOUSE_PATH, {}, authorization=self.client.login())
        if response.get("state") != "000001":
            if response.get("state") == "000401":
                raise ERPConnectionError("erp_warehouse_access_denied", "元仓拒绝读取仓库，请检查账号权限。")
            raise ERPConnectionError("erp_warehouse_query_failed", "元仓仓库查询失败。")

        warehouses = response.get("data")
        if not isinstance(warehouses, list) or not all(isinstance(item, dict) for item in warehouses):
            raise invalid_response()
        return warehouses

    def read_stock_page(
        self, *, warehouse_code: str, external_skus: list[str],
        page: int = 1, page_size: int = MAX_STOCK_PAGE_SIZE,
    ) -> tuple[StockRecord, ...]:
        """按一个仓库和一组已知 SKU 读取一页，按元仓返回顺序保留记录。"""
        if (
            not isinstance(warehouse_code, str) or not warehouse_code.strip()
            or type(page) is not int or page < 1
            or type(page_size) is not int or not 1 <= page_size <= MAX_STOCK_PAGE_SIZE
            or not isinstance(external_skus, (list, tuple))
            or not 1 <= len(external_skus) <= MAX_STOCK_PAGE_SIZE
            or any(not isinstance(sku, str) or not sku.strip() for sku in external_skus)
        ):
            raise ValueError("请提供仓库编码、1 到 100 个 SKU 和有效分页参数。")

        skus = list(dict.fromkeys(sku.strip() for sku in external_skus))
        warehouse_code = warehouse_code.strip()
        payload = {
            "warehouseCode": warehouse_code,
            "customerSku": skus,
            "page": page,
            "prePage": page_size,
        }
        data, _ = self._stock_data(payload, self.client.login())
        expected_skus = set(skus)
        # 留下元仓返回的每一行，方便后续核对同一 SKU 的多条库存。
        return tuple(self._stock_record(item, warehouse_code, expected_skus) for item in data["list"])

    def read_warehouse_stock(self, *, warehouse_code: str) -> tuple[StockRecord, ...]:
        """查完整仓库。元仓测试环境核对通过后，再在部署配置中开启。"""
        if not warehouse_refresh_enabled():
            raise ERPConnectionError(
                "erp_warehouse_refresh_unverified",
                "请先确认元仓支持省略 SKU 的整仓查询，再开启仓库刷新。",
                status_code=503,
            )
        authorization = self.client.login()
        records = []
        seen_pages = set()
        total = None
        page_size = MAX_STOCK_PAGE_SIZE
        for page in range(1, MAX_WAREHOUSE_PAGES + 1):
            data, authorization = self._stock_data({
                "warehouseCode": warehouse_code,
                "page": page,
                "prePage": page_size,
            }, authorization)
            items = data["list"]
            returned_total = data.get("total")
            if (
                type(returned_total) is not int or returned_total < 0
                or type(data.get("page")) is not int or data["page"] != page
                or type(data.get("prePage")) is not int or data["prePage"] != page_size
                or (total is not None and total != returned_total)
                or len(items) != min(page_size, max(0, returned_total - len(records)))
            ):
                raise self._incomplete_stock()
            total = returned_total
            if total > MAX_WAREHOUSE_PAGES * page_size:
                raise ERPConnectionError("erp_stock_limit_exceeded", "仓库数据超过单次刷新上限。")

            if items:
                # 看原始整页是否重复，单条 SKU 重复仍按原样保留。
                page_key = sha256(json.dumps(items, sort_keys=True, default=str).encode()).digest()
                if page_key in seen_pages:
                    raise self._incomplete_stock()
                seen_pages.add(page_key)
            records.extend(self._stock_record(item, warehouse_code, None) for item in items)
            if len(records) == total:
                return tuple(records)
        raise self._incomplete_stock()

    def get_stock(self, *, warehouse_code, external_sku=None, page=1, page_size=20, include_images=True):
        """按调用方页码读取一页，需要卡住仓库、SKU 和元仓返回的分页。"""
        if external_sku is None and not warehouse_refresh_enabled():
            raise ERPConnectionError(
                "erp_warehouse_refresh_unverified", "请先启用元仓整仓查询。", status_code=503,
            )
        payload = {"warehouseCode": warehouse_code, "page": page, "prePage": page_size}
        if external_sku is not None:
            payload["customerSku"] = [external_sku]
        data, authorization = self._stock_data(payload, self.client.login())
        count = data.get("total")
        if (
            type(count) is not int or count < 0
            or type(data.get("page")) is not int or data["page"] != page
            or type(data.get("prePage")) is not int or data["prePage"] != page_size
            or len(data["list"]) != min(page_size, max(0, count - (page - 1) * page_size))
        ):
            raise self._incomplete_stock()
        items = tuple(self._stock_record(item, warehouse_code, None) for item in data["list"])
        if external_sku is not None and any(row.external_sku != external_sku for row in items):
            raise invalid_response()
        if include_images:
            missing_skus = {row.external_sku for row in items if row.image_url is None}
            if missing_skus:
                images = get_stock_images(self.client, authorization, missing_skus)
                items = tuple(
                    replace(row, image_url=images[row.external_sku])
                    if row.image_url is None and row.external_sku in images else row for row in items
                )
        return StockPage(items=items, count=count)

    def get_product_detail(self, *, external_sku):
        return get_product_detail(self.client, external_sku)

    @staticmethod
    def _incomplete_stock():
        return ERPConnectionError("erp_stock_incomplete", "元仓返回的分页数据不完整，请重新刷新。")

    def _stock_data(self, payload, authorization):
        response = self.client.post(STOCK_PATH, payload, authorization=authorization)
        if response.get("state") == "000401":
            # 元仓说登录凭证失效时，再登录试一次，避免一直重复查。
            authorization = self.client.login()
            response = self.client.post(STOCK_PATH, payload, authorization=authorization)
        if response.get("state") in ("000401", "000403"):
            raise ERPConnectionError("erp_stock_access_denied", "元仓拒绝读取库存，请检查账号权限。")
        if response.get("state") == "000429":
            raise ERPConnectionError("erp_stock_rate_limited", "元仓请求过于频繁，请稍后再试。", status_code=429)
        if response.get("state") != "000001":
            raise ERPConnectionError("erp_stock_query_failed", "元仓库存查询失败。")

        data = response.get("data")
        items = data.get("list") if isinstance(data, dict) else None
        if not isinstance(items, list):
            raise invalid_response()
        return data, authorization

    def _stock_record(self, item, warehouse_code, expected_skus):
        if not isinstance(item, dict):
            raise invalid_response()
        sku = item.get("customerSku")
        returned_warehouse = item.get("warehouseCode")
        site_code = item.get("siteCode")
        if (
            not isinstance(sku, str) or not sku.strip()
            or (expected_skus is not None and sku not in expected_skus)
            # SKU 查询兼容旧接口省略仓库的情形，整仓结果必须能核对仓库。
            or (returned_warehouse != warehouse_code and (
                expected_skus is None or returned_warehouse is not None
            ))
            or (site_code is not None and not isinstance(site_code, str))
        ):
            raise invalid_response()
        return StockRecord(
            warehouse_code=warehouse_code,
            site_code=site_code,
            external_sku=sku,
            total=self._quantity(item.get("inventory")),
            available=self._quantity(item.get("available")),
            waiting_for_shelf=self._quantity(item.get("waitShelf")),
            # 备货和调拨的实际含义要跟元仓确认，先分开留着。
            preparing=self._quantity(item.get("prepare")),
            transferring=self._quantity(item.get("transfer")),
            product_name=item["customerSkuName"] if isinstance(item.get("customerSkuName"), str) else None,
            image_url=first_image_url(item.get("productImages")),
        )

    def _quantity(self, value):
        if value is None:
            return None
        if isinstance(value, bool) or not isinstance(value, (str, int, Decimal)):
            raise invalid_response()
        try:
            quantity = Decimal(value)
        except InvalidOperation:
            raise invalid_response() from None
        if not quantity.is_finite():
            raise invalid_response()
        return quantity
