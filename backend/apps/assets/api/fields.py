"""
-*- coding: utf-8 -*-
@File  : fields.py
@Author: 61ackPink
@Time  : 2026/11/23
@Desc  : 公共图片访问地址序列化字段
"""

from rest_framework import serializers


class PublicImageUrlField(serializers.ImageField):
    """通过字段自身绑定的 Django Storage 输出公开图片地址。"""

    def to_representation(self, value):
        """没有对象键时稳定返回 null，不拼接供应商地址。"""
        if not value or not getattr(value, "name", ""):
            return None

        return super().to_representation(value)
