"""
-*- coding: utf-8 -*-
@File  : mapping_views.py
@Author: 61ackPink
@Time  : 2026/11/27
@Desc  : 提供库存 SKU 映射查询和维护接口
"""

from django.db.models import Q
from django.shortcuts import get_object_or_404
from rest_framework import serializers, status

from apps.audit.services import build_audit_context
from apps.inventory.api.serializers import ConfigurationWriteSerializer
from apps.inventory.api.stock_views import StockReadView
from apps.inventory.models import InventoryProductMapping
from apps.inventory.product_mapping import (
    ProductMappingError,
    create_product_mapping,
    delete_product_mapping,
    update_product_mapping,
)
from common.api.responses import CustomResponse


class MappingInfoSerializer(serializers.ModelSerializer):
    product_sku = serializers.CharField(source="product.sku", allow_null=True, read_only=True)
    product_name = serializers.CharField(source="product.name_zh", read_only=True)

    class Meta:
        model = InventoryProductMapping
        fields = (
            "id", "site_id", "connection_id", "external_sku", "product_id",
            "product_sku", "product_name", "created_at", "updated_at",
        )


class MappingQuerySerializer(serializers.Serializer):
    site_id = serializers.IntegerField(min_value=1, required=False)
    keyword = serializers.CharField(max_length=200, required=False, allow_blank=True)


class MappingUpdateSerializer(ConfigurationWriteSerializer):
    product_id = serializers.IntegerField(min_value=1)


class MappingCreateSerializer(MappingUpdateSerializer):
    source_id = serializers.IntegerField(min_value=1)
    record_id = serializers.IntegerField(min_value=1)


class MappingView(StockReadView):
    audit_target_type = "inventory_product_mapping"
    audit_target_kwarg = "mapping_id"

    def handle_exception(self, exc):
        if isinstance(exc, ProductMappingError):
            return CustomResponse(
                data={"code": exc.code}, message=str(exc), status=exc.status_code,
            )
        return super().handle_exception(exc)

    @staticmethod
    def audit_arguments(request):
        return {"operator": request.user, "audit_context": build_audit_context(request)}


class MappingListView(MappingView):
    permission_map = {"GET": "inventory.view", "POST": "inventory.manage_mappings"}

    def get(self, request):
        query = MappingQuerySerializer(data=request.query_params.dict())
        query.is_valid(raise_exception=True)
        mappings = InventoryProductMapping.objects.select_related("product")
        site_id = query.validated_data.get("site_id")
        if site_id is not None:
            mappings = mappings.filter(site_id=site_id)
        keyword = query.validated_data.get("keyword")
        if keyword:
            mappings = mappings.filter(
                Q(external_sku__icontains=keyword) | Q(product__sku__icontains=keyword),
            )
        return self.paginated_response(request, mappings, MappingInfoSerializer)

    def post(self, request):
        payload = MappingCreateSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        mapping = create_product_mapping(**payload.validated_data, **self.audit_arguments(request))
        return CustomResponse(
            data=MappingInfoSerializer(mapping).data,
            message="商品关联成功。",
            status=status.HTTP_201_CREATED,
        )


class MappingDetailView(MappingView):
    permission_map = {
        "GET": "inventory.view", "PATCH": "inventory.manage_mappings",
        "DELETE": "inventory.manage_mappings",
    }

    def get(self, request, mapping_id):
        mapping = get_object_or_404(
            InventoryProductMapping.objects.select_related("product"), pk=mapping_id,
        )
        return CustomResponse(data=MappingInfoSerializer(mapping).data, message="获取库存商品映射成功。")

    def patch(self, request, mapping_id):
        payload = MappingUpdateSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        mapping = update_product_mapping(
            mapping_id=mapping_id, **payload.validated_data, **self.audit_arguments(request),
        )
        return CustomResponse(data=MappingInfoSerializer(mapping).data, message="商品映射已更新。")

    def delete(self, request, mapping_id):
        delete_product_mapping(mapping_id=mapping_id, **self.audit_arguments(request))
        return CustomResponse(data={"id": mapping_id}, message="商品关联已解除。")
