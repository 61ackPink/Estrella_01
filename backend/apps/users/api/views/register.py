"""
-*- coding: utf-8 -*-
@File  : register.py
@Author: 61ackPink
@Time  : 2026/10/26
@Desc  : 用户注册接口
"""

import re

from django.db import transaction
from rest_framework import status
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import AllowAny
from rest_framework.views import APIView

from apps.users.api.serializers import UserRegisterSerializer
from apps.users.exceptions import RegistrationLimitError
from apps.users.services import (
    check_registration_limit,
    get_request_ip,
    record_registration_attempt,
)
from common.api.responses import CustomResponse


DEVICE_ID_PATTERN = re.compile(
    r"^[A-Za-z0-9._-]{8,64}$"
)


class UserRegisterView(APIView):
    """用户注册接口。"""

    authentication_classes = []
    permission_classes = [AllowAny]

    def get_device_id(self, request):
        """读取并检查设备编号。"""
        device_id = request.headers.get(
            "X-Device-ID",
            "",
        ).strip()

        if not device_id:
            raise ValidationError(
                {
                    "X-Device-ID": "缺少设备编号。",
                }
            )

        if not DEVICE_ID_PATTERN.fullmatch(device_id):
            raise ValidationError(
                {
                    "X-Device-ID": (
                        "设备编号长度必须为8～64个字符，"
                        "只能包含字母、数字、点、下划线和短横线。"
                    ),
                }
            )

        return device_id

    @transaction.atomic
    def post(self, request):
        """检查注册次数并创建待审核用户。"""
        device_id = self.get_device_id(request)

        serializer = UserRegisterSerializer(
            data=request.data,
        )
        serializer.is_valid(raise_exception=True)

        try:
            ip_address = get_request_ip(request)

            check_registration_limit(
                ip_address=ip_address,
                device_id=device_id,
            )
        except RegistrationLimitError as exc:
            return CustomResponse(
                data={
                    "code": exc.code,
                    "message": exc.message,
                },
                message=exc.message,
                status=status.HTTP_429_TOO_MANY_REQUESTS,
            )

        user = serializer.save()

        record_registration_attempt(
            user=user,
            ip_address=ip_address,
            device_id=device_id,
        )

        return CustomResponse(
            data=serializer.data,
            message="注册成功，账号等待审核。",
            status=status.HTTP_201_CREATED,
        )