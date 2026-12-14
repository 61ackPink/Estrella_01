import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { expect, it, vi } from 'vitest'

import AppSelect from '@/components/forms/AppSelect.vue'
import { usePermissionStore } from '@/stores/permission'
import IntegrationConnectionsView from '@/views/integrations/IntegrationConnectionsView.vue'
import IntegrationWarehousePanel from '@/views/integrations/IntegrationWarehousePanel.vue'

const request = vi.hoisted(() => ({
  get: vi.fn<(path: string) => Promise<{ data: unknown }>>(),
  patch: vi.fn(),
}))
vi.mock('@/api/request', () => ({ default: request }))
vi.mock('@/config/app', () => ({ appConfig: { apiBaseUrl: 'http://localhost' } }))

it('连接行打开详情，快捷菜单只展示当前用户可用的操作', async () => {
  const connection = { id: 7, name: '元仓连接', provider_code: 'yc', is_active: false }
  request.get.mockResolvedValueOnce({
    data: { code: 200, data: { results: [connection], count: 1, page: 1, page_size: 20, total_pages: 1 } },
  }).mockResolvedValueOnce({ data: { code: 200, data: connection } })
  const pinia = createPinia()
  usePermissionStore(pinia).permissionCodes = ['integrations.connection.view', 'integrations.connection.update', 'integrations.connection.test']
  const view = mount(IntegrationConnectionsView, {
    global: {
      plugins: [pinia],
      stubs: { AppModal: { props: ['modelValue', 'title'],
        template: '<section v-if="modelValue" role="dialog" :aria-label="title"><slot /><slot name="footer" /></section>' } },
    },
  })
  await flushPromises()
  const menu = view.getComponent(AppSelect)
  expect(menu.props('options')).toEqual([
    { label: '编辑基本信息', value: 'basic' },
    { label: '测试 API 连接', value: 'test', disabled: true },
  ])
  menu.vm.$emit('update:modelValue', 'basic')
  await flushPromises()
  expect(view.get('[aria-label="编辑基本信息"]').find('button[aria-label="启用连接"]').exists()).toBe(true)
  expect(request.get).toHaveBeenCalledTimes(1)
  await view.get('[aria-label="编辑基本信息"]').findAll('button').find((button) => button.text() === '取消')!.trigger('click')
  await view.get('button[aria-label="查看连接详情：元仓连接"]').trigger('click')
  await flushPromises()
  expect(view.get('[aria-label="连接详情"]').text()).toContain('元仓连接')
  expect(request.get).toHaveBeenLastCalledWith('/integrations/connections/7/')
  view.unmount()
})

it('启停统计包含所有页，翻页后沿用已读取的统计', async () => {
  const connections = Array.from({ length: 20 }, (_, index) => ({
    id: index + 1, name: `连接 ${index + 1}`, provider_code: 'yc', is_active: true,
  }))
  const lastConnection = { id: 21, name: '停用连接', provider_code: 'yc', is_active: false }
  const firstPage = { data: { code: 200, data: {
    results: connections, count: 21, page: 1, page_size: 20, total_pages: 2,
  } } }
  const secondPage = { data: { code: 200, data: {
    results: [lastConnection], count: 21, page: 2, page_size: 20, total_pages: 2,
  } } }
  request.get.mockReset().mockResolvedValueOnce(firstPage).mockResolvedValueOnce(secondPage)
    .mockResolvedValueOnce(secondPage)
  const pinia = createPinia()
  usePermissionStore(pinia).permissionCodes = ['integrations.connection.view']
  const view = mount(IntegrationConnectionsView, { global: { plugins: [pinia] } })
  await flushPromises()

  const values = view.get('[aria-label="第三方连接统计"] .desktop-stat-cards').findAll('strong')
  expect(values.map((item) => item.text())).toEqual(['21', '20', '1'])
  expect(request.get).toHaveBeenCalledTimes(2)

  await view.get('button[aria-label="下一页"]').trigger('click')
  await flushPromises()
  expect(view.text()).toContain('停用连接')
  expect(values.map((item) => item.text())).toEqual(['21', '20', '1'])
  expect(request.get).toHaveBeenCalledTimes(3)
  view.unmount()
})

it.each([1, 2])('仓库总页数为 %i 时只显示可操作的分页', async (totalPages) => {
  const row = { id: 12, warehouse_code: '055', name: 'YCTH-FULIN', site_code: 'TH', is_enabled: true }
  const count = totalPages === 1 ? 1 : 21
  request.get.mockReset().mockImplementation(async (path) => ({
    data: { code: 200, data: path.endsWith('/defaults/')
      ? { default_warehouse: row }
      : { results: [row], count, page: 1, page_size: 20, total_pages: totalPages } },
  }))
  const pinia = createPinia()
  usePermissionStore(pinia).permissionCodes = ['warehouse.catalog.view']
  const view = mount(IntegrationWarehousePanel, { props: { connectionId: 7 }, global: { plugins: [pinia] } })
  await flushPromises()
  expect(view.text()).toContain(`共 ${count} 个仓库`)
  expect(view.find('[role="switch"]').exists()).toBe(false)
  const pagination = view.find('[aria-label="仓库分页"]')
  expect(pagination.exists()).toBe(totalPages > 1)
  if (totalPages > 1) {
    expect(pagination.classes()).toContain('is-integrated')
    await pagination.get('button[aria-label="下一页"]').trigger('click')
    expect(request.get).toHaveBeenCalledWith('/warehouse/connections/7/warehouses/', { params: { page: 2, page_size: 20 } })
    await flushPromises()
  }
  view.unmount()
})

it('仓库开关等待保存结果，拒绝时保留原状态，重试成功后更新', async () => {
  const row = { id: 12, warehouse_code: '055', name: 'YCTH-FULIN', site_code: 'TH', is_enabled: true }
  request.get.mockReset().mockImplementation(async (path) => ({
    data: { data: path.endsWith('/defaults/') ? { default_warehouse: null }
      : { results: [row, { ...row, id: 13, warehouse_code: '008' }], count: 2, page: 1, page_size: 20, total_pages: 1 } },
  }))
  let rejectSave!: (cause: Error) => void
  request.patch.mockReset().mockReturnValueOnce(new Promise((_, reject) => { rejectSave = reject }))
    .mockResolvedValueOnce({ data: { data: { ...row, is_enabled: false } } })
  const pinia = createPinia()
  usePermissionStore(pinia).permissionCodes = ['warehouse.catalog.view', 'warehouse.catalog.change_status']
  const view = mount(IntegrationWarehousePanel, { props: { connectionId: 7 }, global: { plugins: [pinia] } })
  try {
    await flushPromises()
    const control = view.get('[aria-label="启用仓库 055"]')
    await control.trigger('click')
    await control.trigger('click')
    expect(request.patch).toHaveBeenCalledTimes(1)
    expect(request.patch).toHaveBeenCalledWith('/warehouse/connections/7/warehouses/12/', { is_enabled: false })
    expect(control.attributes('aria-checked')).toBe('true')
    expect(control.attributes('aria-busy')).toBe('true')
    expect(view.get('[aria-label="启用仓库 008"]').attributes('aria-busy')).toBeUndefined()
    rejectSave(new Error('保存失败'))
    await flushPromises()
    expect(control.attributes('aria-checked')).toBe('true')
    expect(control.attributes('disabled')).toBeUndefined()
    await control.trigger('click')
    await flushPromises()
    expect(control.attributes('aria-checked')).toBe('false')
    expect(view.get('[aria-label="启用仓库 008"]').attributes('aria-checked')).toBe('true')
  } finally {
    view.unmount()
  }
})
