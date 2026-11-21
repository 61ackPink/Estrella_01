"""
-*- coding: utf-8 -*-
@File  : product.py
@Author: 61ackPink
@Time  : 2026/11/21
@Desc  : 商品主档查询参数和普通信息返回结构
"""

from rest_framework import serializers

from apps.products.models import Product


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
    url = serializers.ImageField(
        source="image_asset.file",
        read_only=True,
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
