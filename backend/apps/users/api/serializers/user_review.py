"""
-*- coding: utf-8 -*-
@File  : user_review.py
@Author: 61ackPink
@Time  : 2026/10/23
@Desc  : 用户审核参数和用户信息
"""

from rest_framework import serializers

from apps.users.api.serializers.user import UserInfoSerializer


class UserReviewSerializer(serializers.Serializer):
    """检查用户审核参数。"""

    result = serializers.ChoiceField(
        choices=[
            ("approved", "通过"),
            ("rejected", "拒绝"),
        ],
    )
    reason = serializers.CharField(
        max_length=500,
        required=False,
        allow_blank=True,
        default="",
        trim_whitespace=True,
    )

    def validate(self, attrs):
        """拒绝申请时必须填写原因。"""
        if attrs["result"] == "rejected" and not attrs["reason"]:
            raise serializers.ValidationError(
                {
                    "reason": "拒绝申请时必须填写原因。",
                }
            )

        return attrs


class UserReviewInfoSerializer(UserInfoSerializer):
    """用户审核页面显示的信息。"""

    reviewed_by_name = serializers.SerializerMethodField()

    reviewed_at = serializers.DateTimeField(
        read_only=True,
        allow_null=True,
    )
    reviewed_by_id = serializers.IntegerField(
        read_only=True,
        allow_null=True,
    )
    review_reason = serializers.CharField(read_only=True)

    def get_reviewed_by_name(self, obj):
        """审核人优先显示昵称，没有昵称就显示用户名。"""
        if not obj.reviewed_by:
            return None

        return obj.reviewed_by.nickname or obj.reviewed_by.username
