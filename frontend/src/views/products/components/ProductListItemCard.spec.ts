// @vitest-environment jsdom

import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'

import type { ProductListItem } from '@/modules/products/types'
import ProductListItemCard from '@/views/products/components/ProductListItemCard.vue'

const product: ProductListItem = {
  id: 18,
  sku: 'SKU-018',
  name_zh: '测试商品',
  name_en: 'Test product',
  status: 'active',
  status_label: '正常',
  primary_category: {
    id: 3,
    name: '测试分类',
    code: 'TEST',
    is_active: true,
    sort_order: 0,
    is_primary: true,
  },
  primary_image: null,
  tags: [
    {
      id: 8,
      name: '热销',
      is_active: true,
    },
  ],
  created_at: '2026-11-24T10:00:00+08:00',
  updated_at: '2026-11-24T11:00:00+08:00',
}

describe('ProductListItemCard', () => {
  it('卡片视图与选择状态使用同一个详情入口', async () => {
    const wrapper = mount(ProductListItemCard, {
      props: {
        product,
        viewMode: 'grid',
        selectionMode: true,
        selected: true,
      },
    })

    const button = wrapper.get('button.product-entry')
    expect(button.classes()).toContain('is-grid')
    expect(button.classes()).toContain('is-selected')
    expect(button.attributes('aria-pressed')).toBe('true')

    await button.trigger('click')
    expect(wrapper.emitted('activate')).toHaveLength(1)
  })

  it('列表视图展示带标题的主要摘要字段并缩短日期', () => {
    const wrapper = mount(ProductListItemCard, {
      props: {
        product,
        viewMode: 'list',
      },
    })

    expect(wrapper.get('button.product-entry').classes()).toContain('is-list')
    expect(wrapper.text()).toContain('测试商品')
    expect(wrapper.text()).toContain('SKU-018')
    expect(wrapper.text()).toContain('主分类')
    expect(wrapper.text()).toContain('测试分类')
    expect(wrapper.text()).toContain('更新时间')
    expect(wrapper.text()).toContain('2026/11/24')
    expect(wrapper.text()).not.toContain('11:00')
    expect(wrapper.text()).toContain('商品标签')
    expect(wrapper.text()).toContain('热销')
    expect(wrapper.text()).toContain('商品状态')
    expect(wrapper.text()).toContain('正常')
  })

  it('卡片视图只保留核心摘要并让状态与名称同行', () => {
    const wrapper = mount(ProductListItemCard, {
      props: {
        product,
        viewMode: 'grid',
      },
    })

    expect(wrapper.get('.product-title-line').text()).toContain('测试商品')
    expect(wrapper.get('.product-title-line').text()).toContain('正常')
    expect(wrapper.text()).toContain('主分类')
    expect(wrapper.text()).toContain('更新时间')
    expect(wrapper.text()).not.toContain('商品标签')
    expect(wrapper.text()).not.toContain('热销')
    expect(wrapper.text()).not.toContain('商品状态')
  })
})
