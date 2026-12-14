import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, expect, it, vi } from 'vitest'

import AppSelect from '@/components/forms/AppSelect.vue'
import PageManagementView from '@/views/rbac/PageManagementView.vue'

const request = vi.hoisted(() => ({ get: vi.fn() }))
vi.mock('@/api/request', () => ({ default: request }))
vi.mock('@/config/app', () => ({ appConfig: { apiBaseUrl: 'http://localhost' } }))

const pages = ['库存查询', '组合查询'].map((name, index) => ({
  id: index + 1, name, code: 'page_' + index, page_type: 'page', parent_id: null,
  is_active: true, is_visible: true, sort_order: index, children_count: 0,
  created_at: '2026-01-01', updated_at: '2026-01-01',
}))

/** 只模拟网络响应，列表、搜索、分页和详情都使用实际组件。 */
async function renderPages() {
  vi.stubGlobal('matchMedia', () => ({
    matches: false, addEventListener: vi.fn(), removeEventListener: vi.fn(),
  }))
  request.get.mockReset().mockImplementation(async (url: string, config) => {
    if (url === '/rbac/pages/tree/') return { data: { data: [] } }
    if (url === '/rbac/pages/') {
      return { data: { data: { results: pages, count: 22, page: config.params.page, total_pages: 2 } } }
    }
    throw new Error('意外请求 ' + url)
  })
  const view = mount(PageManagementView, { global: { plugins: [createPinia()], stubs: { teleport: true } } })
  await flushPromises()
  return view
}

afterEach(() => {
  vi.useRealTimers()
  vi.unstubAllGlobals()
})

it('第二页连续输入只查询一次第一页，第一页继续搜索也只发一次', async () => {
  const view = await renderPages()
  try {
    await view.get('[aria-label="下一页"]').trigger('click')
    await flushPromises()
    expect(request.get).toHaveBeenLastCalledWith('/rbac/pages/', { params: expect.objectContaining({ page: 2 }) })
    request.get.mockClear()
    vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout'] })
    const input = view.get('input[aria-label="搜索页面"]')
    await input.setValue('库')
    await input.setValue('库存')
    await vi.advanceTimersByTimeAsync(300)
    expect(request.get).toHaveBeenCalledTimes(1)
    expect(request.get).toHaveBeenCalledWith('/rbac/pages/', { params: expect.objectContaining({ page: 1, keyword: '库存' }) })
    await input.setValue('')
    await vi.advanceTimersByTimeAsync(300)
    expect(request.get).toHaveBeenCalledTimes(2)
  } finally {
    view.unmount()
  }
})

it('输入后立即筛选，使用新关键词和状态，不再补发搜索请求', async () => {
  const view = await renderPages()
  try {
    request.get.mockClear()
    vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout'] })
    await view.get('input[aria-label="搜索页面"]').setValue('组合')
    view.findAllComponents(AppSelect).find((item) => item.props('ariaLabel') === '页面状态')!
      .vm.$emit('update:modelValue', 'active')
    await vi.advanceTimersByTimeAsync(300)
    expect(request.get).toHaveBeenCalledTimes(1)
    expect(request.get).toHaveBeenCalledWith('/rbac/pages/', {
      params: expect.objectContaining({ page: 1, keyword: '组合', is_active: true }),
    })
  } finally {
    view.unmount()
  }
})

it('连续刷新时旧统计迟到，保留最新一轮的总数', async () => {
  const view = await renderPages()
  try {
    let finishOld!: (value: unknown) => void
    const original = request.get.getMockImplementation()!
    // 只延迟第一轮的总数请求，让列表先加载完成，可以再次点击刷新。
    let delayed = false
    request.get.mockImplementation((url, config) => {
      if (!delayed && config?.params.page_size === 1 && !config.params.page_type) {
        delayed = true
        return new Promise((resolve) => { finishOld = resolve })
      }
      return original(url, config)
    })
    const refresh = view.get('[aria-label="刷新页面数据"]')
    await refresh.trigger('click')
    await flushPromises()
    await refresh.trigger('click')
    await flushPromises()
    finishOld({ data: { data: { count: 99 } } })
    await flushPromises()
    expect(view.get('.mobile-stat-summary dd').text()).toBe('22')
  } finally {
    view.unmount()
  }
})

it('先关闭再打开另一页，旧详情迟到不能替换新详情', async () => {
  const view = await renderPages()
  try {
    let finishOld!: (value: unknown) => void
    request.get.mockReturnValueOnce(new Promise((resolve) => { finishOld = resolve }))
      .mockResolvedValueOnce({ data: { data: pages[1] } })
    await view.findAll('.tree-card')[0]!.trigger('click')
    await view.get('[aria-label="关闭弹出层"]').trigger('click')
    await view.findAll('.tree-card')[1]!.trigger('click')
    await flushPromises()
    expect(view.get('.page-detail h3').text()).toBe('组合查询')
    finishOld({ data: { data: pages[0] } })
    await flushPromises()
    expect(view.get('.page-detail h3').text()).toBe('组合查询')
  } finally {
    view.unmount()
  }
})

it('重新打开同一页，旧请求失败不能取消新请求的加载状态', async () => {
  const view = await renderPages()
  try {
    let failOld!: (error: Error) => void
    let finishNew!: (value: unknown) => void
    request.get.mockReturnValueOnce(new Promise((_, reject) => { failOld = reject }))
      .mockReturnValueOnce(new Promise((resolve) => { finishNew = resolve }))
    await view.get('.tree-card').trigger('click')
    await view.get('[aria-label="关闭弹出层"]').trigger('click')
    await view.get('.tree-card').trigger('click')
    failOld(new Error('旧请求失败'))
    await flushPromises()
    expect(view.text()).toContain('正在加载页面详情')
    finishNew({ data: { data: pages[0] } })
    await flushPromises()
    expect(view.get('.page-detail h3').text()).toBe('库存查询')
  } finally {
    view.unmount()
  }
})
