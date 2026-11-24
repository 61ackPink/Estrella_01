// @vitest-environment jsdom

import { mount } from '@vue/test-utils'
import { describe, expect, it, vi } from 'vitest'

import AppSortableStrip from '@/components/forms/AppSortableStrip.vue'

function dispatchPointerEvent(
  element: Element,
  type: string,
  properties: Record<string, string | number>,
) {
  const event = new Event(type, { bubbles: true, cancelable: true })
  Object.entries(properties).forEach(([name, value]) => {
    Object.defineProperty(event, name, { configurable: true, value })
  })
  element.dispatchEvent(event)
}

describe('AppSortableStrip', () => {
  it('使用键盘左右键和首尾键输出排序位置', async () => {
    const wrapper = mount(AppSortableStrip, {
      props: {
        itemKeys: [11, 22, 33],
        label: '测试排序条',
        itemLabel: (itemKey) => `图片 ${itemKey}`,
      },
      slots: {
        item: '<span>图片</span>',
      },
    })
    const items = wrapper.findAll<HTMLElement>('.sortable-item')

    await items[1]?.trigger('keydown', { key: 'ArrowLeft' })
    await items[0]?.trigger('keydown', { key: 'End' })

    expect(wrapper.emitted('reorder')).toEqual([
      [1, 0],
      [0, 2],
    ])
    expect(wrapper.text()).toContain('图片 11已移动到第 3 位')
  })

  it('禁用时不输出排序事件', async () => {
    const wrapper = mount(AppSortableStrip, {
      props: {
        itemKeys: [11, 22],
        label: '测试排序条',
        disabled: true,
      },
    })

    await wrapper.findAll<HTMLElement>('.sortable-item')[0]?.trigger('keydown', {
      key: 'ArrowRight',
    })

    expect(wrapper.emitted('reorder')).toBeUndefined()
  })

  it('直接拖动项目到目标卡片后输出起止位置', async () => {
    const wrapper = mount(AppSortableStrip, {
      props: {
        itemKeys: [11, 22, 33],
        label: '测试排序条',
      },
    })
    const items = wrapper.findAll<HTMLElement>('.sortable-item')
    const targetItem = items[2]?.element

    Object.defineProperty(document, 'elementsFromPoint', {
      configurable: true,
      value: () => targetItem ? [targetItem] : [],
    })

    const item = items[0]?.element
    if (!item) throw new Error('缺少可拖动项目')

    dispatchPointerEvent(item, 'pointerdown', {
      pointerId: 7,
      pointerType: 'mouse',
      button: 0,
      clientX: 10,
      clientY: 10,
    })
    dispatchPointerEvent(item, 'pointermove', {
      pointerId: 7,
      pointerType: 'mouse',
      clientX: 120,
      clientY: 10,
    })
    dispatchPointerEvent(item, 'pointerup', {
      pointerId: 7,
      pointerType: 'mouse',
      clientX: 120,
      clientY: 10,
    })
    await wrapper.vm.$nextTick()

    expect(wrapper.emitted('reorder')).toEqual([[0, 2]])
  })

  it('项目内交互控件不会启动拖动', async () => {
    const wrapper = mount(AppSortableStrip, {
      props: {
        itemKeys: [11, 22],
        label: '测试排序条',
      },
      slots: {
        item: '<button type="button">移除</button>',
      },
    })
    const firstItem = wrapper.findAll<HTMLElement>('.sortable-item')[0]?.element
    const button = wrapper.get('button').element
    if (!firstItem) throw new Error('缺少可拖动项目')

    dispatchPointerEvent(button, 'pointerdown', {
      pointerId: 8,
      pointerType: 'mouse',
      button: 0,
      clientX: 10,
      clientY: 10,
    })
    dispatchPointerEvent(firstItem, 'pointermove', {
      pointerId: 8,
      pointerType: 'mouse',
      clientX: 120,
      clientY: 10,
    })
    dispatchPointerEvent(firstItem, 'pointerup', {
      pointerId: 8,
      pointerType: 'mouse',
      clientX: 120,
      clientY: 10,
    })

    expect(wrapper.emitted('reorder')).toBeUndefined()
  })

  it('内容溢出时显示悬浮浏览按钮并按视口宽度滚动', async () => {
    const wrapper = mount(AppSortableStrip, {
      props: {
        itemKeys: [11, 22, 33],
        label: '测试排序条',
      },
    })
    const viewport = wrapper.find<HTMLElement>('.sortable-viewport')
    const scrollBy = vi.fn<(options: ScrollToOptions) => void>()

    Object.defineProperties(viewport.element, {
      clientWidth: { configurable: true, value: 200 },
      scrollWidth: { configurable: true, value: 500 },
      scrollLeft: { configurable: true, value: 0, writable: true },
      scrollBy: { configurable: true, value: scrollBy },
    })
    await viewport.trigger('scroll')

    await wrapper.get('[aria-label="向后查看更多已选项"]').trigger('click')

    expect(scrollBy).toHaveBeenCalledWith({ left: 160, behavior: 'smooth' })
  })
})
