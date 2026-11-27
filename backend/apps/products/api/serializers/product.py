"""
-*- coding: utf-8 -*-
@File  : product.py
@Author: 61ackPink
@Time  : 2026/11/23
@Desc  : 商品主档创建、查询参数和普通信息返回结构
"""

from decimal import Decimal

from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers

from apps.assets.api.fields import PublicImageUrlField
from apps.products.exceptions import ProductManageError
from apps.products.models import Product, ProductCategory, ProductTag
from apps.products.services import create_product, update_product


class ProductCreateSerializer(serializers.Serializer):
    """检查商品草稿创建参数。"""

    sku = serializers.CharField(
        max_length=100,
        required=False,
        allow_blank=True,
        allow_null=True,
        trim_whitespace=True,
        default=None,
    )
    name_zh = serializers.CharField(
        max_length=200,
        required=False,
        allow_blank=True,
        trim_whitespace=True,
        default="",
    )
    name_en = serializers.CharField(
        max_length=200,
        required=False,
        allow_blank=True,
        trim_whitespace=True,
        default="",
    )
    description_zh = serializers.CharField(
        required=False,
        allow_blank=True,
        trim_whitespace=True,
        default="",
    )
    description_en = serializers.CharField(
        required=False,
        allow_blank=True,
        trim_whitespace=True,
        default="",
    )
    length_cm = serializers.DecimalField(
        max_digits=10,
        decimal_places=2,
        min_value=Decimal("0.01"),
        required=False,
        allow_null=True,
        default=None,
    )
    width_cm = serializers.DecimalField(
        max_digits=10,
        decimal_places=2,
        min_value=Decimal("0.01"),
        required=False,
        allow_null=True,
        default=None,
    )
    height_cm = serializers.DecimalField(
        max_digits=10,
        decimal_places=2,
        min_value=Decimal("0.01"),
        required=False,
        allow_null=True,
        default=None,
    )
    weight_g = serializers.DecimalField(
        max_digits=12,
        decimal_places=2,
        min_value=Decimal("0.01"),
        required=False,
        allow_null=True,
        default=None,
    )
    category_ids = serializers.ListField(
        child=serializers.IntegerField(min_value=1),
        required=False,
        allow_empty=True,
        default=list,
    )
    tag_ids = serializers.ListField(
        child=serializers.IntegerField(min_value=1),
        required=False,
        allow_empty=True,
        default=list,
    )

    def validate_sku(self, value):
        """SKU 为空时保存为 NULL，非空时不区分大小写检查重复。"""
        value = (value or "").strip() or None

        if value and Product.objects.filter(sku__iexact=value).exists():
            raise serializers.ValidationError("这个 SKU 已经被使用。")

        return value

    def validate_category_ids(self, value):
        """新商品只能选择不重复的普通启用分类。"""
        if len(value) != len(set(value)):
            raise serializers.ValidationError("商品分类不能重复选择。")

        available_count = ProductCategory.objects.filter(
            pk__in=value,
            is_active=True,
            is_system=False,
        ).count()
        if available_count != len(value):
            raise serializers.ValidationError(
                "商品分类不存在、已停用或属于系统分类。"
            )

        return value

    def validate_tag_ids(self, value):
        """新商品只能选择不重复的启用标签。"""
        if len(value) != len(set(value)):
            raise serializers.ValidationError("商品标签不能重复选择。")

        available_count = ProductTag.objects.filter(
            pk__in=value,
            is_active=True,
        ).count()
        if available_count != len(value):
            raise serializers.ValidationError("商品标签不存在或已停用。")

        return value

    def validate(self, attrs):
        """创建接口固定草稿状态，且不提前接收后续阶段字段。"""
        unsupported_fields = {
            "status": "创建商品时固定为草稿，状态请在后续状态接口修改。",
            "image_ids": "商品图片关系将在后续阶段提供。",
            "images": "商品图片关系将在后续阶段提供。",
            "sensitive_info": "商品敏感资料将在独立接口提供。",
            "purchase_cost": "商品敏感资料将在独立接口提供。",
            "purchase_currency": "商品敏感资料将在独立接口提供。",
            "reference_price": "商品敏感资料将在独立接口提供。",
            "reference_currency": "商品敏感资料将在独立接口提供。",
            "purchase_url": "商品敏感资料将在独立接口提供。",
            "contact_phone": "商品敏感资料将在独立接口提供。",
            "purchase_notes": "商品敏感资料将在独立接口提供。",
        }
        errors = {
            field: message
            for field, message in unsupported_fields.items()
            if field in self.initial_data
        }
        if errors:
            raise serializers.ValidationError(errors)

        return attrs

    def create(self, validated_data):
        """调用商品服务创建草稿。"""
        try:
            return create_product(**validated_data)
        except ProductManageError as exc:
            raise serializers.ValidationError(
                {
                    "code": exc.code,
                    "message": exc.message,
                }
            ) from exc
        except DjangoValidationError as exc:
            if hasattr(exc, "message_dict"):
                raise serializers.ValidationError(
                    exc.message_dict
                ) from exc

            raise serializers.ValidationError(
                {"non_field_errors": exc.messages}
            ) from exc


class ProductUpdateSerializer(ProductCreateSerializer):
    """检查商品普通字段和关系局部修改参数。"""

    category_ids = serializers.ListField(
        child=serializers.IntegerField(min_value=1),
        required=False,
        allow_empty=True,
    )
    tag_ids = serializers.ListField(
        child=serializers.IntegerField(min_value=1),
        required=False,
        allow_empty=True,
    )

    def validate_sku(self, value):
        """SKU 不能与当前商品以外的数据重复。"""
        value = (value or "").strip() or None

        if value and Product.objects.exclude(
            pk=self.instance.pk,
        ).filter(sku__iexact=value).exists():
            raise serializers.ValidationError("这个 SKU 已经被使用。")

        return value

    def validate(self, attrs):
        """至少提交一个本阶段支持的修改字段。"""
        attrs = super().validate(attrs)
        if not attrs:
            raise serializers.ValidationError("请填写要修改的商品信息。")

        return attrs

    def update(self, instance, validated_data):
        """调用商品服务修改普通字段和关系。"""
        try:
            return update_product(
                product_id=instance.pk,
                **validated_data,
            )
        except DjangoValidationError as exc:
            if hasattr(exc, "message_dict"):
                raise serializers.ValidationError(
                    exc.message_dict
                ) from exc

            raise serializers.ValidationError(
                {"non_field_errors": exc.messages}
            ) from exc


class ProductQuerySerializer(serializers.Serializer):
    """检查商品主档列表查询参数。"""

    keyword = serializers.CharField(
        max_length=100,
        required=False,
        allow_blank=True,
        trim_whitespace=True,
    )
    sku = serializers.CharField(
        max_length=100,
        required=False,
        allow_blank=True,
        trim_whitespace=True,
    )
    status = serializers.ChoiceField(
        choices=Product.Status.choices,
        required=False,
    )
    category_id = serializers.IntegerField(
        min_value=1,
        required=False,
    )
    tag_id = serializers.IntegerField(
        min_value=1,
        required=False,
    )


class ProductCategoryRelationInfoSerializer(serializers.Serializer):
    """返回商品分类关系摘要。"""

    id = serializers.IntegerField(source="category_id", read_only=True)
    name = serializers.CharField(source="category.name", read_only=True)
    code = serializers.CharField(
        source="category.code",
        read_only=True,
        allow_null=True,
    )
    is_active = serializers.BooleanField(
        source="category.is_active",
        read_only=True,
    )
    sort_order = serializers.IntegerField(read_only=True)
    is_primary = serializers.SerializerMethodField()

    def get_is_primary(self, obj):
        """排序第一项是主分类。"""
        return obj.sort_order == 0


class ProductTagRelationInfoSerializer(serializers.Serializer):
    """返回商品标签摘要。"""

    id = serializers.IntegerField(source="tag_id", read_only=True)
    name = serializers.CharField(source="tag.name", read_only=True)
    is_active = serializers.BooleanField(
        source="tag.is_active",
        read_only=True,
    )


class ProductImageRelationInfoSerializer(serializers.Serializer):
    """返回商品图片关系摘要，不暴露存储对象键。"""

    id = serializers.IntegerField(source="image_asset_id", read_only=True)
    url = PublicImageUrlField(
        source="image_asset.file",
        read_only=True,
    )
    thumbnail_url = PublicImageUrlField(
        source="image_asset.thumbnail",
        read_only=True,
        allow_null=True,
    )
    original_filename = serializers.CharField(
        source="image_asset.original_filename",
        read_only=True,
    )
    image_format = serializers.CharField(
        source="image_asset.image_format",
        read_only=True,
    )
    width = serializers.IntegerField(
        source="image_asset.width",
        read_only=True,
    )
    height = serializers.IntegerField(
        source="image_asset.height",
        read_only=True,
    )
    sort_order = serializers.IntegerField(read_only=True)
    is_primary = serializers.SerializerMethodField()

    def get_is_primary(self, obj):
        """排序第一项是主图。"""
        return obj.sort_order == 0


class ProductUserInfoSerializer(serializers.Serializer):
    """返回商品创建人或修改人的最小公开信息。"""

    id = serializers.IntegerField(read_only=True)
    username = serializers.CharField(read_only=True)
    nickname = serializers.CharField(read_only=True)


class ProductListInfoSerializer(serializers.Serializer):
    """商品列表返回结构。"""

    id = serializers.IntegerField(read_only=True)
    sku = serializers.CharField(read_only=True, allow_null=True)
    name_zh = serializers.CharField(read_only=True)
    name_en = serializers.CharField(read_only=True)
    status = serializers.CharField(read_only=True)
    status_label = serializers.CharField(
        source="get_status_display",
        read_only=True,
    )
    primary_category = serializers.SerializerMethodField()
    primary_image = serializers.SerializerMethodField()
    tags = serializers.SerializerMethodField()
    created_at = serializers.DateTimeField(read_only=True)
    updated_at = serializers.DateTimeField(read_only=True)

    def get_primary_category(self, obj):
        """返回排序第一项分类，没有关系时返回 null。"""
        relations = getattr(obj, "ordered_category_relations", [])
        if not relations:
            return None

        return ProductCategoryRelationInfoSerializer(
            relations[0],
            context=self.context,
        ).data

    def get_primary_image(self, obj):
        """返回排序第一项图片，没有关系时返回 null。"""
        relations = getattr(obj, "ordered_image_relations", [])
        if not relations:
            return None

        return ProductImageRelationInfoSerializer(
            relations[0],
            context=self.context,
        ).data

    def get_tags(self, obj):
        """返回商品当前标签摘要。"""
        relations = getattr(obj, "ordered_tag_relations", [])
        return ProductTagRelationInfoSerializer(
            relations,
            many=True,
            context=self.context,
        ).data


class ProductDetailInfoSerializer(ProductListInfoSerializer):
    """商品详情返回普通字段和全部公开关系。"""

    description_zh = serializers.CharField(read_only=True)
    description_en = serializers.CharField(read_only=True)
    length_cm = serializers.DecimalField(
        max_digits=10,
        decimal_places=2,
        read_only=True,
        allow_null=True,
    )
    width_cm = serializers.DecimalField(
        max_digits=10,
        decimal_places=2,
        read_only=True,
        allow_null=True,
    )
    height_cm = serializers.DecimalField(
        max_digits=10,
        decimal_places=2,
        read_only=True,
        allow_null=True,
    )
    weight_g = serializers.DecimalField(
        max_digits=12,
        decimal_places=2,
        read_only=True,
        allow_null=True,
    )
    categories = serializers.SerializerMethodField()
    images = serializers.SerializerMethodField()
    created_by = ProductUserInfoSerializer(read_only=True, allow_null=True)
    updated_by = ProductUserInfoSerializer(read_only=True, allow_null=True)

    def get_categories(self, obj):
        """按商品分类顺序返回全部分类。"""
        relations = getattr(obj, "ordered_category_relations", [])
        return ProductCategoryRelationInfoSerializer(
            relations,
            many=True,
            context=self.context,
        ).data

    def get_images(self, obj):
        """按商品图片顺序返回全部图片。"""
        relations = getattr(obj, "ordered_image_relations", [])
        return ProductImageRelationInfoSerializer(
            relations,
            many=True,
            context=self.context,
        ).data
