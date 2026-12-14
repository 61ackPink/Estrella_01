// @vitest-environment jsdom

import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'

import AppPagination from '@/components/data-display/AppPagination.vue'

describe('AppPagination', () => {
  it('窄屏可单独隐藏范围，保留总数和翻页操作', async () => {
    const wrapper = mount(AppPagination, {
      props: { currentPage: 2, totalPages: 2, totalItems: 23, pageSize: 20, itemLabel: '个仓库' },
    })
    expect(wrapper.get('.pagination-range').text()).toBe('显示 21-23，')
    expect(wrapper.get('.pagination-description').text()).toBe('显示 21-23，共 23 个仓库')
    await wrapper.get('[aria-label="上一页"]').trigger('click')
    expect(wrapper.emitted('change')).toEqual([[1]])
    await wrapper.setProps({ currentPage: 1, totalItems: 0, totalPages: 0 })
    expect(wrapper.find('.pagination-range').exists()).toBe(false)
    expect(wrapper.get('.pagination-description').text()).toBe('共 0 个仓库')
  })

  it('初始加载时使用稳定占位并禁用翻页', () => {
    const wrapper = mount(AppPagination, {
      props: {
        currentPage: 1,
        totalPages: 1,
        totalItems: 0,
        pageSize: 12,
        loading: true,
      },
    })

    expect(wrapper.classes()).toContain('is-loading')
    expect(wrapper.text()).toContain('正在加载数据')
    expect(wrapper.get('.pagination-controls strong').text()).toBe('—')
    expect(wrapper.findAll('button').every((button) => button.attributes('disabled') !== undefined)).toBe(true)
  })
})
