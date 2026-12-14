import { mount } from '@vue/test-utils'
import { nextTick } from 'vue'
import { expect, it } from 'vitest'

import AppTabs from '@/components/navigation/AppTabs.vue'

it.each(['segmented', 'underline'] as const)('%s 切换到屏幕外的标签时只滚动标签栏', async (variant) => {
  const wrapper = mount(AppTabs, {
    props: {
      variant,
      modelValue: 'a',
      options: ['a', 'b', 'c'].map((value) => ({ label: value, value })),
    },
  })
  const root = wrapper.element as HTMLElement
  // jsdom 不计算布局，用能放下两个标签的宽度模拟手机。
  Object.defineProperties(root, { clientWidth: { value: 200 }, scrollWidth: { value: 300 } })
  wrapper.findAll('button').forEach((button, index) => {
    Object.defineProperties(button.element, {
      offsetLeft: { value: index * 100 },
      offsetWidth: { value: 100 },
    })
  })
  await wrapper.setProps({ modelValue: 'c' })
  await nextTick()
  expect(root.scrollLeft).toBe(100)
  await wrapper.setProps({ modelValue: 'b' })
  await nextTick()
  expect(root.scrollLeft).toBe(100)
  await wrapper.setProps({ modelValue: 'a' })
  await nextTick()
  expect(root.scrollLeft).toBe(0)
  wrapper.unmount()
})
