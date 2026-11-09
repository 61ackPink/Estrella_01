"""
-*- coding: utf-8 -*-
@File  : page.py
@Author: 61ackPink
@Time  : 2026/11/03
@Desc  : 页面列表参数和页面信息
"""

import re

from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers

from apps.rbac.exceptions import PageManageError
from apps.rbac.models import Page
from apps.rbac.services import (
    create_page,
    update_page,
)


PAGE_CODE_PATTERN = re.compile(
    r"^[a-z][a-z0-9_]{1,99}$"
)
COMPONENT_KEY_PATTERN = re.compile(
    r"^[a-z][a-z0-9-]*$"
)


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
    component_key = serializers.CharField(
        read_only=True,
        allow_null=True,
    )
    sort_order = serializers.IntegerField(read_only=True)
    is_visible = serializers.BooleanField(read_only=True)
    is_active = serializers.BooleanField(read_only=True)
    children_count = serializers.IntegerField(read_only=True)
    created_at = serializers.DateTimeField(read_only=True)
    updated_at = serializers.DateTimeField(read_only=True)


class PageCreateSerializer(serializers.Serializer):
    """检查创建页面参数。"""

    name = serializers.CharField(max_length=50)
    code = serializers.CharField(max_length=100)
    page_type = serializers.ChoiceField(
        choices=Page.Type.choices,
        default=Page.Type.PAGE,
    )
    parent_id = serializers.IntegerField(
        required=False,
        allow_null=True,
        min_value=1,
    )
    route_path = serializers.CharField(
        max_length=255,
        required=False,
        allow_blank=True,
        default="",
    )
    icon = serializers.CharField(
        max_length=100,
        required=False,
        allow_blank=True,
        default="",
    )
    component_key = serializers.CharField(
        max_length=100,
        required=False,
        allow_blank=True,
        allow_null=True,
        default=None,
    )
    sort_order = serializers.IntegerField(
        required=False,
        min_value=0,
        default=0,
    )
    is_visible = serializers.BooleanField(
        required=False,
        default=True,
    )
    is_active = serializers.BooleanField(
        required=False,
        default=True,
    )

    def validate_name(self, value):
        """清理页面名称。"""
        return value.strip()

    def validate_code(self, value):
        """检查页面编码格式和重复情况。"""
        value = value.strip().lower()

        if not PAGE_CODE_PATTERN.fullmatch(value):
            raise serializers.ValidationError(
                "页面编码长度必须为2～100个字符，"
                "只能包含小写字母、数字和下划线，"
                "并且必须以小写字母开头。"
            )

        if Page.objects.filter(
            code__iexact=value,
        ).exists():
            raise serializers.ValidationError(
                "这个页面编码已经被使用。"
            )

        return value

    def validate_route_path(self, value):
        """路由不为空时必须以斜杠开头。"""
        value = value.strip()

        if value and not value.startswith("/"):
            raise serializers.ValidationError(
                "路由路径必须以/开头。"
            )

        return value

    def validate(self, attrs):
        """检查页面类型和前端组件标识。"""
        component_key = attrs.get("component_key")

        if isinstance(component_key, str):
            component_key = component_key.strip()

        if attrs["page_type"] == Page.Type.DIRECTORY:
            if component_key:
                raise serializers.ValidationError({
                    "component_key": "目录不能设置前端组件。",
                })

            attrs["component_key"] = None
            return attrs

        if not component_key:
            raise serializers.ValidationError({
                "component_key": "普通页面必须选择前端组件。",
            })

        if not COMPONENT_KEY_PATTERN.fullmatch(component_key):
            raise serializers.ValidationError({
                "component_key": (
                    "组件标识只能包含小写字母、数字和短横线。"
                ),
            })

        attrs["component_key"] = component_key
        return attrs

    def create(self, validated_data):
        """调用页面服务创建页面。"""
        try:
            return create_page(**validated_data)
        except PageManageError as exc:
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
                {
                    "non_field_errors": exc.messages,
                }
            ) from exc


class PageUpdateSerializer(serializers.Serializer):
    """检查修改页面参数。"""

    name = serializers.CharField(
        max_length=50,
        required=False,
    )
    code = serializers.CharField(
        max_length=100,
        required=False,
    )
    page_type = serializers.ChoiceField(
        choices=Page.Type.choices,
        required=False,
    )
    parent_id = serializers.IntegerField(
        required=False,
        allow_null=True,
        min_value=1,
    )
    route_path = serializers.CharField(
        max_length=255,
        required=False,
        allow_blank=True,
    )
    icon = serializers.CharField(
        max_length=100,
        required=False,
        allow_blank=True,
    )
    component_key = serializers.CharField(
        max_length=100,
        required=False,
        allow_blank=True,
        allow_null=True,
    )
    sort_order = serializers.IntegerField(
        required=False,
        min_value=0,
    )
    is_visible = serializers.BooleanField(
        required=False,
    )
    is_active = serializers.BooleanField(
        required=False,
    )

    def validate_name(self, value):
        """清理页面名称。"""
        return value.strip()

    def validate_code(self, value):
        """检查页面编码格式和重复情况。"""
        value = value.strip().lower()

        if not PAGE_CODE_PATTERN.fullmatch(value):
            raise serializers.ValidationError(
                "页面编码长度必须为2～100个字符，"
                "只能包含小写字母、数字和下划线，"
                "并且必须以小写字母开头。"
            )

        code_exists = Page.objects.filter(
            code__iexact=value,
        ).exclude(
            pk=self.instance.pk,
        ).exists()

        if code_exists:
            raise serializers.ValidationError(
                "这个页面编码已经被使用。"
            )

        return value

    def validate_route_path(self, value):
        """路由不为空时必须以斜杠开头。"""
        value = value.strip()

        if value and not value.startswith("/"):
            raise serializers.ValidationError(
                "路由路径必须以/开头。"
            )

        return value

    def validate(self, attrs):
        """至少填写一个要修改的字段。"""
        if not attrs:
            raise serializers.ValidationError(
                "请填写要修改的页面信息。"
            )

        page_type = attrs.get("page_type", self.instance.page_type)
        component_key = attrs.get(
            "component_key",
            self.instance.component_key,
        )

        if isinstance(component_key, str):
            component_key = component_key.strip()

        if page_type == Page.Type.DIRECTORY:
            if "component_key" in attrs and component_key:
                raise serializers.ValidationError({
                    "component_key": "目录不能设置前端组件。",
                })

            if self.instance.component_key is not None:
                attrs["component_key"] = None

            return attrs

        if not component_key:
            raise serializers.ValidationError({
                "component_key": "普通页面必须选择前端组件。",
            })

        if not COMPONENT_KEY_PATTERN.fullmatch(component_key):
            raise serializers.ValidationError({
                "component_key": (
                    "组件标识只能包含小写字母、数字和短横线。"
                ),
            })

        if "component_key" in attrs:
            attrs["component_key"] = component_key

        return attrs

    def update(self, instance, validated_data):
        """调用页面服务修改页面。"""
        try:
            return update_page(
                page_id=instance.pk,
                **validated_data,
            )
        except PageManageError as exc:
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
                {
                    "non_field_errors": exc.messages,
                }
            ) from exc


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
    component_key = serializers.CharField(
        read_only=True,
        allow_null=True,
    )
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
