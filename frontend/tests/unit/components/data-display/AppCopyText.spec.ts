import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { h } from 'vue'

import AppCopyText from '@/components/data-display/AppCopyText.vue'
import { useMessage } from '@/composables/useMessage'

describe('公共文本复制', () => {
  const writeText = vi.fn<(text: string) => Promise<void>>()
  const message = useMessage()

  beforeEach(() => {
    writeText.mockReset()
    message.clear()
    vi.stubGlobal('navigator', { clipboard: { writeText } })
  })

  afterEach(() => {
    vi.unstubAllGlobals()
  })

  it('复制原始文本并提示成功，点击复制不会触发父层操作', async () => {
    const text = '  055-ABC  '
    const parentClick = vi.fn<() => void>()
    writeText.mockResolvedValue(undefined)
    const view = mount({
      render: () => h('div', { onClick: parentClick }, [
        h(AppCopyText, { text, label: '复制商品编码' }),
      ]),
    })
    const button = view.get('button[aria-label="复制商品编码"]')
    await button.get('.app-copy-text-value').trigger('click')
    await flushPromises()

    expect(writeText).toHaveBeenCalledExactlyOnceWith(text)
    expect(parentClick).not.toHaveBeenCalled()
    expect(message.messages.value.find((item) => !item.leaving)).toMatchObject({
      type: 'success',
      text: `已复制：${text}`,
    })
    view.unmount()
  })

  it('浏览器拒绝写入时提示手动复制', async () => {
    writeText.mockRejectedValue(new Error('Clipboard write denied'))
    const view = mount(AppCopyText, { props: { text: '055' } })
    await view.get('.app-copy-text-icon').trigger('click')
    await flushPromises()

    expect(message.messages.value.find((item) => !item.leaving)).toMatchObject({
      type: 'error',
      text: '复制失败，请选中文本手动复制。',
    })
    view.unmount()
  })
})
