"""
-*- coding: utf-8 -*-
@File  : product_mapping_service.py
@Author: 61ackPink
@Time : 2026/12/15 16:11
@Desc : 管理海外仓商品与内部商品主档的关联关系
"""

from collections.abc import Iterable

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models import Exists, F, OuterRef, Q, QuerySet

from apps.audit.services import create_operation_log
from apps.integrations.models import IntegrationConnection
from apps.integrations.warehouse.query import get_products
from apps.inventory.models import ProductMapping
from apps.products.models import Product
from apps.warehouse.models import Warehouse


def _validate_product_sku(connection_id: int, product_sku: str) -> tuple[IntegrationConnection, str]:
    """校验海外仓商品 SKU，返回查询时使用的连接和清理后的 SKU。"""

    # 1. 只清理首尾空格，保留服务商 SKU 的原始大小写。
    product_sku = product_sku.strip() if isinstance(product_sku, str) else ""
    if not product_sku or len(product_sku) > 100:
        raise ValidationError(
            "海外仓商品 SKU 不能为空且不能超过 100 个字符。",
            code="product_sku_invalid",
        )

    # 2. 复用连接下的商品缓存。查询失败时保留原异常，禁止继续写入。
    connection, products = get_products(connection_id)
    if not any(row["product_sku"] == product_sku for row in products["results"]):
        raise ValidationError("当前连接下没有这个海外仓商品。", code="product_sku_not_found")

    return connection, product_sku


def _get_site_code(connection_id: int, warehouse_id: int, *, for_update: bool = False) -> str:
    """从当前连接下已启用的仓库读取站点编码，入库时锁定仓库再核对一次。"""
    warehouses = Warehouse.objects.filter(pk=warehouse_id, connection_id=connection_id)
    if for_update:
        warehouses = warehouses.select_for_update()
    else:
        # 查询选项和写入前的预检只读取连接状态，不加载凭据。
        warehouses = warehouses.annotate(connection_active=F("connection__is_active"))

    warehouse = warehouses.first()
    if warehouse is None:
        raise ValidationError("该连接下没有这个仓库。", code="warehouse_not_available")

    # 入库时由 _save_mapping() 先锁定并核对连接。
    if not for_update and not warehouse.connection_active:
        raise ValidationError("该第三方连接已停用。", code="connection_inactive")

    if not warehouse.is_enabled:
        raise ValidationError("该仓库已停用。", code="warehouse_inactive")

    site_code = (warehouse.site_code or "").strip()
    if not site_code:
        raise ValidationError("该仓库缺少站点编码，无法建立商品关联。", code="warehouse_site_missing")

    return site_code


def _get_mapping(connection_id: int, mapping_id: int, *, for_update: bool = False) -> ProductMapping:
    """按连接和关联编号获取记录，避免操作其他连接下的关联。"""
    mappings = ProductMapping.objects.filter(connection_id=connection_id, pk=mapping_id)
    if for_update:
        mappings = mappings.select_for_update()

    mapping = mappings.first()
    if mapping is None:
        raise ValidationError("商品关联不存在。", code="product_mapping_not_found")

    return mapping


def _log_mapping(mapping: ProductMapping, action: str, operator, audit_context, *, previous=None):
    """记录关联变更，不写入商品成本及第三方凭据。"""
    names = {"create": "建立商品关联", "update": "修改商品关联", "delete": "解除商品关联"}
    changes = {
        "connection_id": mapping.connection_id,
        "site_code": mapping.site_code,
        "product_sku": mapping.product_sku,
        "product_id": mapping.product_id,
        "internal_sku": mapping.product.sku,
    }
    if previous is not None:
        changes["product_id"] = {"before": previous.pk, "after": mapping.product_id}
        changes["internal_sku"] = {"before": previous.sku, "after": mapping.product.sku}

    create_operation_log(
        operator=operator,
        module="inventory",
        action=f"inventory.product_mapping.{action}",
        action_name=names[action],
        target_type="product_mapping",
        target_id=mapping.pk,
        target_name=mapping.product_sku,
        changes=changes,
        audit_context=audit_context,
    )


@transaction.atomic
def _save_mapping(
        *, connection: IntegrationConnection, warehouse_id: int, site_code: str, product_sku: str,
        product_id: int, operator, audit_context, original: ProductMapping | None = None,
) -> ProductMapping:
    """锁定本地记录，保存关联和操作日志。original 为空时创建，否则修改。"""

    # 1. 等待商品列表期间，连接可能已经停用、换密或被删除。
    current = IntegrationConnection.objects.select_for_update().filter(pk=connection.pk).first()
    if current is None:
        raise ValidationError("第三方连接不存在。", code="connection_not_found")
    if not current.is_active:
        raise ValidationError("该第三方连接已停用。", code="connection_inactive")
    if (
            current.provider_code != connection.provider_code
            or current.credential_ciphertext != connection.credential_ciphertext
            or _get_site_code(current.pk, warehouse_id, for_update=True) != site_code
    ):
        raise ValidationError("连接或站点已变更，请刷新后重试。", code="product_mapping_conflict")

    # 2. 核对要关联的内部商品。
    product = Product.objects.select_for_update().filter(pk=product_id).first()
    if product is None:
        raise ValidationError("内部商品不存在。", code="product_not_found")
    if product.status != Product.Status.ACTIVE:
        raise ValidationError("只能关联状态正常的内部商品。", code="product_inactive")

    # 3. 同一连接、同一站点下，海外仓商品和内部商品必须一对一。
    mappings = ProductMapping.objects.filter(connection=current, site_code=site_code)
    previous = None
    if original is None:
        if mappings.filter(product_sku=product_sku).exists():
            raise ValidationError("该海外仓商品已关联内部商品。", code="product_sku_already_mapped")

        mapping = ProductMapping(
            connection=current, site_code=site_code, product_sku=product_sku, created_by=operator,
        )
    else:
        # 查询商品期间其他人可能已经修改了关联，不能覆盖对方的操作。
        mapping = _get_mapping(current.pk, original.pk, for_update=True)
        if (
                mapping.updated_at != original.updated_at or mapping.product_id != original.product_id
                or mapping.site_code != site_code or mapping.product_sku != product_sku
        ):
            raise ValidationError("商品关联已变更，请刷新后重试。", code="product_mapping_conflict")
        if mapping.product_id == product.pk:
            return mapping
        previous = mapping.product

    if mappings.filter(product=product).exists():
        raise ValidationError("该内部商品在当前站点已关联其他海外仓商品。", code="product_already_mapped")

    # 4. 数据库唯一约束兜底。其他数据库错误原样抛出，整个事务回滚。
    mapping.product = product
    try:
        if original is None:
            mapping.save(force_insert=True)
        else:
            mapping.save(update_fields=["product", "updated_at"])
    except IntegrityError as exc:
        if "inv_map_site_sku_uniq" in str(exc) or "inv_map_site_product_uniq" in str(exc):
            raise ValidationError("商品关联已发生变化，请刷新后重试。", code="product_mapping_conflict") from exc
        raise

    # 5. 只在关联发生变化时记录操作日志。
    action = "create" if original is None else "update"
    _log_mapping(mapping, action, operator, audit_context, previous=previous)
    return mapping


def create_mapping(
        *, connection_id: int, warehouse_id: int, product_sku: str,
        product_id: int, operator=None, audit_context=None,
) -> ProductMapping:
    """
    建立海外仓商品与内部商品主档的关联关系。

    Args:
        connection_id: 第三方连接 ID。
        warehouse_id: 本地仓库 ID，用于确定站点。
        product_sku: 海外仓商品 SKU。
        product_id: 内部商品 ID。
        operator: 当前操作人。
        audit_context: 操作日志上下文。

    Returns:
        创建成功的商品关联对象。
    """
    # 先核对仓库，在数据库事务外读取商品列表。
    site_code = _get_site_code(connection_id, warehouse_id)
    connection, product_sku = _validate_product_sku(connection_id, product_sku)
    return _save_mapping(
        connection=connection, warehouse_id=warehouse_id, site_code=site_code,
        product_sku=product_sku, product_id=product_id, operator=operator, audit_context=audit_context,
    )


def update_mapping(
        *, connection_id: int, warehouse_id: int, mapping_id: int,
        product_id: int, operator=None, audit_context=None,
) -> ProductMapping:
    """为指定关联更换内部商品，保留原站点、海外仓 SKU 和创建人，返回修改后的关联。"""
    original = _get_mapping(connection_id, mapping_id)
    site_code = _get_site_code(connection_id, warehouse_id)
    if original.site_code != site_code:
        raise ValidationError("该商品关联不属于当前站点。", code="product_mapping_site_mismatch")

    connection, product_sku = _validate_product_sku(connection_id, original.product_sku)
    return _save_mapping(
        connection=connection, warehouse_id=warehouse_id, site_code=site_code,
        product_sku=product_sku, product_id=product_id, operator=operator, audit_context=audit_context,
        original=original,
    )


@transaction.atomic
def delete_mapping(*, connection_id: int, mapping_id: int, operator=None, audit_context=None) -> None:
    """解除当前连接下的指定关联。只删除本地关联，不依赖服务商在线。"""
    mapping = _get_mapping(connection_id, mapping_id, for_update=True)

    # 删除后模型实例的主键会被清空，先记录日志，删除失败时一并回滚。
    _log_mapping(mapping, "delete", operator, audit_context)
    mapping.delete()


def get_product_options(*, connection_id: int, warehouse_id: int, keyword: str = "") -> QuerySet:
    """搜索正常状态的内部商品，按当前连接和站点标记是否已关联，由视图分页。"""
    site_code = _get_site_code(connection_id, warehouse_id)

    # 1. 只搜索本地商品主档，不读取成本、图片和其他关联资料。
    products = Product.objects.filter(status=Product.Status.ACTIVE)
    if keyword:
        products = products.filter(
            Q(sku__icontains=keyword) | Q(name_zh__icontains=keyword) | Q(name_en__icontains=keyword)
        )

    # 2. 在同一条商品查询中判断关联状态，保留已关联商品供前端禁选。
    mappings = ProductMapping.objects.filter(
        connection_id=connection_id,
        site_code=site_code,
        product_id=OuterRef("pk"),
    )
    return (
        products.annotate(is_mapped=Exists(mappings))
        .values("id", "sku", "name_zh", "is_mapped")
        .order_by("sku", "id")
    )


def get_mappings(
        *, connection_id: int, site_code: str | None, product_skus: Iterable[str],
) -> dict[str, ProductMapping]:
    """按连接、站点和海外仓 SKU 批量查询，返回以海外仓 SKU 为键的关联字典。"""
    site_code = (site_code or "").strip()
    if not site_code:
        return {}

    skus = {sku.strip() for sku in product_skus if isinstance(sku, str) and sku.strip()}
    if not skus:
        return {}

    # 一次获取关联和内部商品，避免逐条查询商品主档。
    mappings = ProductMapping.objects.select_related("product").filter(
        connection_id=connection_id,
        site_code=site_code,
        product_sku__in=skus,
    )
    return {mapping.product_sku: mapping for mapping in mappings if mapping.product_sku in skus}
