import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { expect, it, vi } from 'vitest'

import AppSelect from '@/components/forms/AppSelect.vue'
import { usePermissionStore } from '@/stores/permission'
import IntegrationStockView from '@/views/inventory/IntegrationStockView.vue'
import InventoryWorkspace from '@/views/inventory/InventoryWorkspace.vue'

const request = vi.hoisted(() => ({
  get: vi.fn<(path: string, config?: unknown) => Promise<{ data: unknown }>>(),
}))
vi.mock('@/api/request', () => ({ default: request }))
vi.mock('@/config/app', () => ({ appConfig: { apiBaseUrl: 'http://localhost' } }))

it('普通库存角色用新版 ID 读取默认仓，搜索和分页不发出额外库存请求', async () => {
  const warehouse = { id: 12, warehouse_code: '055', name: '默认仓', site_code: 'TH', is_enabled: true }
  const rows = Array.from({ length: 23 }, (_, index) => ({
    product_sku: `ITEM-${index + 1}`, product_name: index === 22 ? '最后一个商品' : null,
    image_url: null, available_quantity: index === 22 ? 0 : 1, pending_quantity: null,
    occupied_quantity: null, prepare_quantity: null, erp_sku: null, product_name_en: null,
  }))
  request.get.mockReset().mockImplementation(async (url: string) => {
    const responses: Record<string, object> = {
      '/integrations/connections/': { total_pages: 1, results: [{ id: 7, name: '新版元仓', is_active: true }] },
      '/warehouse/connections/7/warehouses/': { total_pages: 1, results: [warehouse] },
      '/warehouse/connections/7/defaults/': { default_warehouse: warehouse },
      '/inventory/stock/': {
        connection_id: 7, warehouse, results: rows, count: 23, fetched_at: '2026-12-12T12:00:00+08:00',
      },
    }
    if (!responses[url]) throw new Error(`测试收到了意外请求：${url}`)
    return { data: { code: 200, data: responses[url] } }
  })
  const pinia = createPinia()
  usePermissionStore(pinia).permissionCodes = ['inventory.view', 'integrations.connection.view', 'warehouse.catalog.view']
  const view = mount(InventoryWorkspace, {
    global: {
      plugins: [pinia],
      stubs: { AppResponsiveFilterBar: { template: '<div><slot name="filters"/><slot name="tools"/></div>' } },
    },
  })
  await flushPromises()
  expect(view.findComponent(IntegrationStockView).exists()).toBe(true)
  expect(view.find('[aria-label="库存版本"]').exists()).toBe(false)
  expect(request.get).toHaveBeenLastCalledWith('/inventory/stock/', { params: { connection_id: 7, warehouse_id: 12 } })
  expect(view.findAll('.inventory-row')).toHaveLength(20)
  await view.get('button[aria-label="下一页"]').trigger('click')
  expect(view.findAll('.inventory-row')).toHaveLength(3)
  const search = view.get('input[aria-label="搜索库存 SKU 或商品名"]')
  await search.setValue('item-23')
  expect(view.findAll('.inventory-row')).toHaveLength(1)
  expect(view.get('.inventory-row').text()).toContain('ITEM-23')
  await search.setValue('')
  const filter = view.findAllComponents(AppSelect).find((item) => item.props('ariaLabel') === '库存状态')!
  filter.vm.$emit('update:modelValue', 'empty')
  await flushPromises()
  expect(view.findAll('.inventory-row')).toHaveLength(1)
  expect(request.get.mock.calls.filter(([url]) => url === '/inventory/stock/')).toHaveLength(1)
  await view.get('button[aria-label="刷新库存"]').trigger('click')
  await flushPromises()
  expect(request.get.mock.calls.filter(([url]) => url === '/inventory/stock/')).toHaveLength(2)
  view.unmount()
})

it('缺少新版选项权限时提示授权，不向新版接口发请求', () => {
  request.get.mockClear()
  const pinia = createPinia()
  usePermissionStore(pinia).permissionCodes = ['inventory.view']
  const view = mount(InventoryWorkspace, { global: { plugins: [pinia] } })
  expect(view.text()).toContain('请联系管理员授予库存查看、第三方连接查看和仓库清单查看权限。')
  expect(request.get).not.toHaveBeenCalled()
  view.unmount()
})
