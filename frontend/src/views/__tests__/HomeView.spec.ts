import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'

import HomeView from '../HomeView.vue'

describe('HomeView', () => {
  it('显示项目名称和初始化状态', () => {
    const wrapper = mount(HomeView)

    expect(wrapper.get('h1').text()).toBe('Estrella')
    expect(wrapper.text()).toContain('前端项目已初始化。')
  })
})
