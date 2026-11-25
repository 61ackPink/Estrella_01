// @vitest-environment jsdom

import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'

import AppDataState from '@/components/data-display/AppDataState.vue'

describe('AppDataState', () => {
  it('支持填满稳定数据容器', () => {
    const wrapper = mount(AppDataState, {
      props: {
        title: '正在加载页面',
        variant: 'loading',
        fill: true,
      },
    })

    expect(wrapper.classes()).toContain('is-loading')
    expect(wrapper.classes()).toContain('is-fill')
    expect(wrapper.text()).toContain('正在加载页面')
  })
})
