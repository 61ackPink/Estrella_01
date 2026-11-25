// @vitest-environment jsdom

import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'

import AppDataRegion from '@/components/data-display/AppDataRegion.vue'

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

  it('后台更新时保留内容并展示轻量更新状态', () => {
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
    expect(wrapper.find('.region-updating').text()).toContain('正在更新')
    expect(wrapper.find('.pagination').exists()).toBe(true)
    expect(wrapper.classes()).toContain('is-updating')
  })

  it('当前没有内容时使用稳定加载状态等待新结果', () => {
    const wrapper = mount(AppDataRegion, {
      props: {
        updating: true,
        empty: true,
      },
    })

    expect(wrapper.classes()).toContain('is-loading')
    expect(wrapper.find('.region-updating').exists()).toBe(false)
    expect(wrapper.text()).toContain('正在加载数据')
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
    expect(wrapper.find('.region-content').exists()).toBe(true)
  })
})
