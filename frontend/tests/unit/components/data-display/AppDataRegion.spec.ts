// @vitest-environment jsdom

import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'

import AppDataRegion from '@/components/data-display/AppDataRegion.vue'
import AppDataState from '@/components/data-display/AppDataState.vue'

describe('AppDataRegion', () => {
  it('在同一个稳定区域中展示首次加载状态', () => {
    const wrapper = mount(AppDataRegion, {
      props: {
        loading: true,
        loadingTitle: '正在加载商品',
        loadingDescription: '正在获取最新商品信息。',
      },
    })

    expect(wrapper.classes()).toContain('is-loading')
    expect(wrapper.find('.region-state').classes()).toContain('is-fill')
    expect(wrapper.text()).toContain('正在加载商品')
    expect(wrapper.attributes('aria-busy')).toBe('true')
  })

  it('后台更新时保留内容且不插入加载动画', () => {
    const wrapper = mount(AppDataRegion, {
      props: {
        updating: true,
        contentKey: 2,
      },
      slots: {
        default: '<div class="records">已有商品</div>',
        footer: '<div class="pagination">分页</div>',
      },
    })

    expect(wrapper.find('.records').exists()).toBe(true)
    expect(wrapper.find('.region-updating').exists()).toBe(false)
    expect(wrapper.find('.pagination').exists()).toBe(true)
    expect(wrapper.attributes('aria-busy')).toBe('true')
  })

  it('后台更新没有内容时保留当前空态，避免插入第二段加载动画', () => {
    const wrapper = mount(AppDataRegion, {
      props: {
        updating: true,
        empty: true,
      },
    })

    expect(wrapper.classes()).toContain('is-empty')
    expect(wrapper.find('.region-updating').exists()).toBe(false)
    expect(wrapper.text()).toContain('暂无数据')
  })

  it('无内容切换到另一组无内容结果时更新状态节点以触发过渡', async () => {
    const wrapper = mount(AppDataRegion, {
      props: {
        empty: true,
        contentKey: 'draft-1',
      },
    })

    const firstStateKey = wrapper.findComponent(AppDataState).vm.$.vnode.key
    await wrapper.setProps({ contentKey: 'disabled-2' })
    const nextStateKey = wrapper.findComponent(AppDataState).vm.$.vnode.key

    expect(firstStateKey).toBe('empty-draft-1')
    expect(nextStateKey).toBe('empty-disabled-2')
  })

  it('加载失败时通过公共重试入口通知页面', async () => {
    const wrapper = mount(AppDataRegion, {
      props: {
        error: '网络连接失败',
        errorTitle: '商品列表加载失败',
      },
    })

    expect(wrapper.text()).toContain('网络连接失败')
    await wrapper.get('.region-state button').trigger('click')
    expect(wrapper.emitted('retry')).toHaveLength(1)
  })

  it('支持为长列表启用内部滚动区', () => {
    const wrapper = mount(AppDataRegion, {
      props: {
        scrollable: true,
      },
      slots: {
        default: '<div class="records">操作日志</div>',
      },
    })

    expect(wrapper.classes()).toContain('is-scrollable')
    expect(wrapper.find('.region-content-shell').exists()).toBe(true)
    expect(wrapper.find('.region-content').exists()).toBe(true)
  })

  it('内容版本变化使用与页面切换一致的公共过渡', () => {
    const wrapper = mount(AppDataRegion, {
      props: {
        contentKey: 'status-all',
      },
      slots: {
        default: '<div class="records">商品列表</div>',
      },
    })

    const pageTransitions = wrapper.findAll('transition-stub[name="app-fade-slide"]')
    expect(wrapper.find('.region-content-shell').exists()).toBe(true)
    expect(pageTransitions).toHaveLength(2)
    expect(pageTransitions.every((transition) => transition.attributes('mode') === 'out-in')).toBe(true)
    expect(wrapper.html()).toContain('商品列表')
  })
})
