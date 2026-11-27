// @vitest-environment jsdom

import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'

import AppPagination from '@/components/data-display/AppPagination.vue'

describe('AppPagination', () => {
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
