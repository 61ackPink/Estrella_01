"""
-*- coding: utf-8 -*-
@File  : test_10_registration_limit.py
@Author: 61ackPink
@Time  : 2026/10/26
@Desc  : 用户注册次数限制测试
"""

from django.test import TestCase, override_settings
from rest_framework import status
from rest_framework.test import APIClient

from apps.users.models import RegistrationAttempt, User


class RegistrationLimitTests(TestCase):
    """用户注册次数限制测试。"""

    def setUp(self):
        """创建接口测试工具。"""
        self.client = APIClient()
        self.register_url = "/api/users/register/"

    def get_register_data(
        self,
        *,
        username="RegisterUser",
        email="register@example.com",
    ):
        """生成注册参数。"""
        return {
            "username": username,
            "nickname": f"{username}昵称",
            "email": email,
            "password": "SecurePassword123!",
            "password_confirm": "SecurePassword123!",
        }

    def test_successful_registration_is_recorded(self):
        """注册成功后应该保存注册记录。"""
        response = self.client.post(
            self.register_url,
            self.get_register_data(),
            format="json",
            HTTP_X_DEVICE_ID="test-device-001",
            REMOTE_ADDR="10.0.0.1",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_201_CREATED,
        )
        self.assertEqual(
            RegistrationAttempt.objects.count(),
            1,
        )

        attempt = RegistrationAttempt.objects.get()

        self.assertEqual(
            attempt.ip_address,
            "10.0.0.1",
        )
        self.assertEqual(
            attempt.device_id,
            "test-device-001",
        )
        self.assertEqual(
            attempt.user.username,
            "RegisterUser",
        )

    def test_missing_device_id_is_rejected(self):
        """没有设备编号时不能注册。"""
        response = self.client.post(
            self.register_url,
            self.get_register_data(),
            format="json",
            REMOTE_ADDR="10.0.0.2",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )
        self.assertEqual(
            User.objects.count(),
            0,
        )
        self.assertEqual(
            RegistrationAttempt.objects.count(),
            0,
        )

    @override_settings(
        REGISTRATION_LIMIT={
            "IP_DAILY": 20,
            "DEVICE_DAILY": 1,
        }
    )
    def test_device_daily_limit(self):
        """同一个设备超过每天限制后不能注册。"""
        RegistrationAttempt.objects.create(
            ip_address="10.0.0.3",
            device_id="limited-device-001",
        )

        response = self.client.post(
            self.register_url,
            self.get_register_data(
                username="DeviceLimitUser",
                email="device-limit@example.com",
            ),
            format="json",
            HTTP_X_DEVICE_ID="limited-device-001",
            REMOTE_ADDR="10.0.0.4",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_429_TOO_MANY_REQUESTS,
        )
        self.assertEqual(
            response.data["code"],
            "device_registration_limit",
        )
        self.assertFalse(
            User.objects.filter(
                username="DeviceLimitUser",
            ).exists()
        )

    @override_settings(
        REGISTRATION_LIMIT={
            "IP_DAILY": 1,
            "DEVICE_DAILY": 3,
        }
    )
    def test_ip_daily_limit(self):
        """同一个IP超过每天限制后不能注册。"""
        RegistrationAttempt.objects.create(
            ip_address="10.0.0.5",
            device_id="first-device-001",
        )

        response = self.client.post(
            self.register_url,
            self.get_register_data(
                username="IpLimitUser",
                email="ip-limit@example.com",
            ),
            format="json",
            HTTP_X_DEVICE_ID="second-device-001",
            REMOTE_ADDR="10.0.0.5",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_429_TOO_MANY_REQUESTS,
        )
        self.assertEqual(
            response.data["code"],
            "ip_registration_limit",
        )
        self.assertFalse(
            User.objects.filter(
                username="IpLimitUser",
            ).exists()
        )

    def test_failed_registration_is_not_recorded(self):
        """用户名重复时不增加注册次数。"""
        user = User(
            username="ExistingUser",
            nickname="已有用户",
            email="existing@example.com",
            status=User.Status.PENDING_REVIEW,
        )
        user.set_password("SecurePassword123!")
        user.save()

        response = self.client.post(
            self.register_url,
            self.get_register_data(
                username="ExistingUser",
                email="existing@example.com",
            ),
            format="json",
            HTTP_X_DEVICE_ID="test-device-002",
            REMOTE_ADDR="10.0.0.6",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )
        self.assertEqual(
            RegistrationAttempt.objects.count(),
            0,
        )