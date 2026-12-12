import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { expect, it, vi } from 'vitest'

import AppSelect from '@/components/forms/AppSelect.vue'
import { usePermissionStore } from '@/stores/permission'
import IntegrationConnectionsView from '@/views/integrations/IntegrationConnectionsView.vue'
import IntegrationWarehousePanel from '@/views/integrations/IntegrationWarehousePanel.vue'

const request = vi.hoisted(() => ({
  get: vi.fn<(path: string) => Promise<{ data: unknown }>>(),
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
