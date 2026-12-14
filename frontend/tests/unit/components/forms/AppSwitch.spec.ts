import { mount } from '@vue/test-utils'
import { expect, it } from 'vitest'

import AppSwitch from '@/components/forms/AppSwitch.vue'

it('使用有名称的原生按钮，点击只通知页面，收到新值后才改变显示', async () => {
  const view = mount(AppSwitch, { props: { label: '启用仓库', modelValue: false } })
  const button = view.get('button[role="switch"]')
  expect(button.attributes('type')).toBe('button')
  expect(button.attributes('aria-label')).toBe('启用仓库')
  await button.trigger('click')
  expect(view.emitted('update:modelValue')).toEqual([[true]])
  expect(button.attributes('aria-checked')).toBe('false')
  await view.setProps({ modelValue: true })
  expect(button.attributes('aria-checked')).toBe('true')
  await button.trigger('click')
  expect(view.emitted('update:modelValue')).toEqual([[true], [false]])
})

it('禁用或保存时不可操作，恢复后可以继续切换', async () => {
  const view = mount(AppSwitch, { props: { label: '允许访问', modelValue: true, disabled: true } })
  expect(view.attributes('disabled')).toBeDefined()
  await view.trigger('click')
  await view.setProps({ disabled: false, loading: true })
  expect(view.attributes('aria-busy')).toBe('true')
  expect(view.attributes('disabled')).toBeDefined()
  await view.trigger('click')
  expect(view.emitted('update:modelValue')).toBeUndefined()
  await view.setProps({ loading: false })
  expect(view.attributes('aria-busy')).toBeUndefined()
  await view.trigger('click')
  expect(view.emitted('update:modelValue')).toEqual([[false]])
})
