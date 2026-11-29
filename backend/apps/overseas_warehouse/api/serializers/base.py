"""
-*- coding: utf-8 -*-
@File  : base.py
@Author: 61ackPink
@Time  : 2026/11/27
@Desc  : 检查库存写请求提交的字段
"""

from rest_framework import serializers


class ConfigurationWriteSerializer(serializers.Serializer):
    def validate(self, attrs):
        unsupported = set(self.initial_data) - self.fields.keys()
        if unsupported:
            raise serializers.ValidationError({
                field: ["该字段不支持写入。"] for field in sorted(unsupported)
            })
        if not attrs:
            raise serializers.ValidationError("请至少提交一个可修改字段。")
        return attrs
