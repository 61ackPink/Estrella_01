"""
-*- coding: utf-8 -*-
@File  : credential_validator.py
@Author: 61ackPink
@Time : 2026/12/11 17:18
@Desc : 根据服务商凭据配置，统一校验第三方连接凭据
"""

from django.core.exceptions import ValidationError

from apps.integrations.config import credential_config


def validate_credentials(provider_code: str, credentials: dict) -> dict:
    """
    根据服务商配置校验第三方连接凭据。

    Args:
        provider_code: 服务商编码，例如 yc。
        credentials: 用户提交的分组凭据字典。

    Returns:
        校验通过后的原始凭据字典。
    """

    # 1. 获取当前服务商的凭据配置。
    config = credential_config.provider.get(provider_code)

    if config is None:
        raise ValidationError({
            "provider_code": "该服务商暂未配置凭据规则。"
        })

    # 2. 检查凭据数据类型。
    if not isinstance(credentials, dict):
        raise ValidationError({
            "credentials": "凭据必须为字典。"
        })

    # 3. 检查是否包含未配置的授权方式。
    if credentials.keys() - config.keys():
        raise ValidationError({
            "credentials": "包含不支持的授权方式。"
        })

    # 4. 遍历当前服务商支持的所有授权方式。
    for auth_type, rule in config.items():

        # 检查当前授权方式是否已经提交。
        if auth_type not in credentials:

            # 必填的授权方式必须提交。
            if rule["required"]:
                raise ValidationError({
                    "credentials": f"请配置 {auth_type} 授权凭据。"
                })

            # 选填的授权方式未提交时，跳过后续校验。
            continue

        # 5. 获取当前授权方式的凭据及字段配置。
        auth_credentials = credentials[auth_type]
        fields = rule["fields"]

        if not isinstance(auth_credentials, dict):
            raise ValidationError({
                "credentials": f"{auth_type} 授权凭据必须为字典。"
            })

        # 6. 检查是否包含未配置的凭据字段。
        if auth_credentials.keys() - fields.keys():
            raise ValidationError({
                "credentials": f"{auth_type} 包含不支持的凭据字段。"
            })

        # 7. 逐个校验当前授权方式需要的字段。
        for field_name, field_label in fields.items():

            # 获取用户提交的字段值。
            value = auth_credentials.get(field_name)

            # 检查字段是否为非空字符串。
            if not isinstance(value, str) or not value.strip():
                raise ValidationError({
                    "credentials": f"请填写有效的{field_label}。"
                })

            # 限制单个凭据字段的最大长度。
            if len(value) > 1024:
                raise ValidationError({
                    "credentials": f"{field_label}不能超过1024个字符。"
                })

    # 8. 校验通过，保留并返回原始凭据。
    return credentials


def normalize_credentials(provider_code: str, credentials: dict) -> dict:
    """
    统一第三方连接的新旧凭据结构。

    Args:
        provider_code: 服务商编码。
        credentials: 数据库解密后的凭据字典。

    Returns:
        校验通过的分组凭据字典。
    """

    # 1. 兼容元仓旧版凭据。
    #    旧版直接保存 app_key 和 app_secret，
    #    新版统一放在 api 授权分组下。
    if (
            provider_code == "yc"
            and isinstance(credentials, dict)
            and credentials.keys() == {"app_key", "app_secret"}
    ):
        credentials = {
            "api": credentials,
        }

    # 2. 根据当前服务商的凭据配置进行统一校验。
    return validate_credentials(provider_code, credentials)