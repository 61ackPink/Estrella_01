"""
-*- coding: utf-8 -*-
@File  : page.py
@Author: 61ackPink
@Time  : 2026/11/03
@Desc  : 页面列表参数和页面信息
"""

from rest_framework import serializers

from apps.rbac.models import Page


class PageQuerySerializer(serializers.Serializer):
    """检查页面列表查询参数。"""

    keyword = serializers.CharField(
        max_length=100,
        required=False,
        allow_blank=True,
        trim_whitespace=True,
    )
    page_type = serializers.ChoiceField(
        choices=Page.Type.choices,
        required=False,
    )
    is_active = serializers.BooleanField(
        required=False,
        allow_null=True,
        default=None,
    )


class PageInfoSerializer(serializers.Serializer):
    """页面列表显示的信息。"""

    id = serializers.IntegerField(read_only=True)
    name = serializers.CharField(read_only=True)
    code = serializers.CharField(read_only=True)
    page_type = serializers.CharField(read_only=True)
    page_type_label = serializers.CharField(
        source="get_page_type_display",
        read_only=True,
    )
    parent_id = serializers.IntegerField(
        read_only=True,
        allow_null=True,
    )
    parent_name = serializers.CharField(
        source="parent.name",
        read_only=True,
        allow_null=True,
    )
    route_path = serializers.CharField(read_only=True)
    icon = serializers.CharField(read_only=True)
    sort_order = serializers.IntegerField(read_only=True)
    is_visible = serializers.BooleanField(read_only=True)
    is_active = serializers.BooleanField(read_only=True)
    children_count = serializers.IntegerField(read_only=True)
    created_at = serializers.DateTimeField(read_only=True)
    updated_at = serializers.DateTimeField(read_only=True)


class PageTreeSerializer(serializers.Serializer):
    """树形页面信息。"""

    id = serializers.IntegerField(read_only=True)
    name = serializers.CharField(read_only=True)
    code = serializers.CharField(read_only=True)
    page_type = serializers.CharField(read_only=True)
    page_type_label = serializers.CharField(read_only=True)
    parent_id = serializers.IntegerField(
        read_only=True,
        allow_null=True,
    )
    route_path = serializers.CharField(read_only=True)
    icon = serializers.CharField(read_only=True)
    sort_order = serializers.IntegerField(read_only=True)
    is_visible = serializers.BooleanField(read_only=True)
    is_active = serializers.BooleanField(read_only=True)
    children = serializers.SerializerMethodField()

    def get_children(self, obj):
        """递归返回当前页面的下级页面。"""
        return PageTreeSerializer(
            obj["children"],
            many=True,
        ).data
