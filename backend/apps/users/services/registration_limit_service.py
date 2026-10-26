"""
-*- coding: utf-8 -*-
@File  : registration_limit_service.py
@Author: 61ackPink
@Time  : 2026/10/26
@Desc  : 用户注册次数限制
"""

from datetime import timedelta

from django.conf import settings
from django.utils import timezone

from apps.users.exceptions import RegistrationLimitError
from apps.users.models import RegistrationAttempt


def get_request_ip(request):
    """获取本次请求的IP地址。"""
    ip_address = request.META.get(
        "REMOTE_ADDR",
        "",
    ).strip()

    if not ip_address:
        raise RegistrationLimitError(
            "没有获取到请求IP。",
            code="missing_ip_address",
        )

    return ip_address


def get_today_range():
    """获取今天的开始时间和结束时间。"""
    current_time = timezone.localtime()

    start_time = current_time.replace(
        hour=0,
        minute=0,
        second=0,
        microsecond=0,
    )
    end_time = start_time + timedelta(days=1)

    return start_time, end_time


def check_registration_limit(*, ip_address, device_id):
    """检查IP和设备今天的注册次数。"""
    start_time, end_time = get_today_range()

    ip_count = RegistrationAttempt.objects.filter(
        ip_address=ip_address,
        created_at__gte=start_time,
        created_at__lt=end_time,
    ).count()

    if ip_count >= settings.REGISTRATION_LIMIT["IP_DAILY"]:
        raise RegistrationLimitError(
            "今天提交的注册申请过多，请明天再试。",
            code="ip_registration_limit",
        )

    device_count = RegistrationAttempt.objects.filter(
        device_id=device_id,
        created_at__gte=start_time,
        created_at__lt=end_time,
    ).count()

    if (
        device_count
        >= settings.REGISTRATION_LIMIT["DEVICE_DAILY"]
    ):
        raise RegistrationLimitError(
            "当前设备今天提交的注册申请过多，请明天再试。",
            code="device_registration_limit",
        )


def record_registration_attempt(
    *,
    user,
    ip_address,
    device_id,
):
    """保存一次成功提交的注册申请。"""
    return RegistrationAttempt.objects.create(
        user=user,
        ip_address=ip_address,
        device_id=device_id,
    )