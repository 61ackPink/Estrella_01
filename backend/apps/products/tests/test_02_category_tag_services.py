"""
-*- coding: utf-8 -*-
@File  : test_02_category_tag_services.py
@Author: 61ackPink
@Time  : 2026/11/20
@Desc  : 商品分类和标签服务测试
"""

from django.test import TestCase

from apps.audit.models import OperationLog
from apps.audit.services import (
    build_operation_log_presentation,
    get_operation_log_module_name,
)
from apps.products.exceptions import ProductCategoryManageError
from apps.products.models import (
    Product,
    ProductCategory,
    ProductCategoryRelation,
    ProductTagRelation,
)
from apps.products.models.category import (
    UNCATEGORIZED_CATEGORY_CODE,
)
from apps.products.services import (
    create_product_category,
    create_product_tag,
    delete_product_category,
    delete_product_tag,
    update_product_category,
)
from apps.users.models import User


class ProductCategoryServiceTests(TestCase):
    """分类服务维护主分类和未分类回退规则。"""

    def setUp(self):
        self.operator = _create_root_user("CategoryRoot")
        self.product = Product.objects.create(name_zh="测试商品")

    def test_create_category_records_operation_log(self):
        """创建分类保存普通分类并记录审计。"""
        category = create_product_category(
            name="礼盒",
            operator=self.operator,
        )

        log = OperationLog.objects.get(
            action="product_categories.create",
        )
        self.assertEqual(log.target_id, str(category.pk))
        self.assertEqual(log.target_name, "礼盒")
        self.assertEqual(log.summary, "新增了商品分类【礼盒】")

    def test_update_category_log_has_product_presentation(self):
        """分类修改日志使用商品模块和结构化字段展示。"""
        category = ProductCategory.objects.create(name="旧分类")

        update_product_category(
            category_id=category.pk,
            name="新分类",
            operator=self.operator,
        )

        log = OperationLog.objects.get(
            action="product_categories.update",
        )
        presentation = build_operation_log_presentation(log)
        self.assertEqual(get_operation_log_module_name(log), "商品分类")
        self.assertEqual(log.summary, "将名称【旧分类】修改为【新分类】")
        self.assertEqual(presentation["changes"][0]["label"], "名称")

    def test_delete_primary_category_promotes_next_category(self):
        """删除主分类后，第二个分类递补为主分类。"""
        primary = ProductCategory.objects.create(name="主分类")
        secondary = ProductCategory.objects.create(name="第二分类")
        ProductCategoryRelation.objects.create(
            product=self.product,
            category=primary,
            sort_order=0,
        )
        ProductCategoryRelation.objects.create(
            product=self.product,
            category=secondary,
            sort_order=1,
        )

        affected_count = delete_product_category(
            category_id=primary.pk,
            operator=self.operator,
        )

        relation = self.product.category_relations.get()
        self.assertEqual(affected_count, 1)
        self.assertEqual(relation.category, secondary)
        self.assertEqual(relation.sort_order, 0)

    def test_delete_last_category_falls_back_to_uncategorized(self):
        """删除最后一个分类后自动关联系统未分类。"""
        category = ProductCategory.objects.create(name="唯一分类")
        ProductCategoryRelation.objects.create(
            product=self.product,
            category=category,
            sort_order=0,
        )

        delete_product_category(
            category_id=category.pk,
            operator=self.operator,
        )

        relation = self.product.category_relations.select_related(
            "category",
        ).get()
        self.assertEqual(
            relation.category.code,
            UNCATEGORIZED_CATEGORY_CODE,
        )
        self.assertEqual(relation.sort_order, 0)

    def test_system_category_cannot_be_deleted_or_disabled(self):
        """系统未分类必须始终可以作为安全回退。"""
        category = ProductCategory.objects.get(
            code=UNCATEGORIZED_CATEGORY_CODE,
        )

        with self.assertRaises(ProductCategoryManageError) as delete_error:
            delete_product_category(
                category_id=category.pk,
                operator=self.operator,
            )

        with self.assertRaises(ProductCategoryManageError) as update_error:
            update_product_category(
                category_id=category.pk,
                is_active=False,
                operator=self.operator,
            )

        self.assertEqual(
            delete_error.exception.code,
            "system_category_delete_protected",
        )
        self.assertEqual(
            update_error.exception.code,
            "system_category_status_protected",
        )


class ProductTagServiceTests(TestCase):
    """标签删除只解除关系并保留商品。"""

    def setUp(self):
        self.operator = _create_root_user("TagRoot")
        self.product = Product.objects.create(name_zh="测试商品")

    def test_delete_tag_removes_relation_and_records_count(self):
        """删除标签返回受影响商品数量并记录日志。"""
        tag = create_product_tag(
            name="新品",
            operator=self.operator,
        )
        ProductTagRelation.objects.create(
            product=self.product,
            tag=tag,
        )

        affected_count = delete_product_tag(
            tag_id=tag.pk,
            operator=self.operator,
        )

        self.assertEqual(affected_count, 1)
        self.assertTrue(Product.objects.filter(pk=self.product.pk).exists())
        self.assertFalse(ProductTagRelation.objects.exists())
        log = OperationLog.objects.get(action="product_tags.delete")
        self.assertEqual(log.changes["affected_product_count"], 1)


def _create_root_user(username):
    """创建不依赖角色授权的测试根管理员。"""
    user = User(
        username=username,
        nickname=username,
        status=User.Status.ACTIVE,
        is_root=True,
    )
    user.set_password("SecurePassword123!")
    user.save()
    return user
