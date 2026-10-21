from django.apps import AppConfig


class ExampleConfig(AppConfig):
    """示例 App 的 Django 配置。"""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.example"
    verbose_name = "示例模板"