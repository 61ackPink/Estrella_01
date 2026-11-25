// @vitest-environment jsdom

import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'

import AppBatchModeButton from '@/components/actions/AppBatchModeButton.vue'

describe('AppBatchModeButton', () => {
  it('根据批量模式统一切换图标、文字和按下状态', async () => {
    const wrapper = mount(AppBatchModeButton, { props: { active: false } })

    expect(wrapper.text()).toContain('批量管理')
    expect(wrapper.get('button').attributes('aria-pressed')).toBe('false')
    expect(wrapper.get('i').classes()).toContain('bi-check2-square')

    await wrapper.setProps({ active: true })

    expect(wrapper.text()).toContain('退出批量管理')
    expect(wrapper.get('button').attributes('aria-pressed')).toBe('true')
    expect(wrapper.get('button').classes()).toContain('is-selection-mode')
    expect(wrapper.get('i').classes()).toContain('bi-x-lg')
  })

  it('点击时向业务页面发出事件', async () => {
    const wrapper = mount(AppBatchModeButton, { props: { active: false } })

    await wrapper.get('button').trigger('click')

    expect(wrapper.emitted('click')).toHaveLength(1)
  })
})
