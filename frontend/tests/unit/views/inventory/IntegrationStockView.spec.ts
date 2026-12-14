import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { expect, it, vi } from 'vitest'

import AppSelect from '@/components/forms/AppSelect.vue'
import AppResponsiveFilterBar from '@/components/layout/AppResponsiveFilterBar.vue'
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
    image_url: null, available_quantity: index === 22 ? 0 : index === 1 ? null : 1, pending_quantity: null,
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
  usePermissionStore(pinia).permissionCodes = ['inventory.stock.view', 'integrations.connection.view', 'warehouse.catalog.view']
  const view = mount(InventoryWorkspace, {
    global: {
      plugins: [pinia],
      stubs: { teleport: true, AppResponsiveFilterBar: { props: ['activeFilterCount', 'canReset'],
        template: '<div><slot name="filters"/><slot name="tools"/></div>' } },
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
  expect(view.get('.inventory-row').classes()).toContain('app-data-list')
  await view.get('.app-copy-text').trigger('click')
  expect(view.find('[role="dialog"]').exists()).toBe(false)
  await view.get('.inventory-row').trigger('click')
  const detail = view.get('[role="dialog"][aria-label="商品详情"]')
  expect(detail.text()).toContain('ITEM-23')
  expect(detail.text()).toContain('默认仓')
  expect(detail.text()).toContain('055')
  expect(detail.text()).toContain('可用库存0')
  expect(detail.text()).toContain('待上架—')
  expect(request.get).toHaveBeenCalledTimes(4)
  await detail.get('[aria-label="关闭弹出层"]').trigger('click')
  expect(view.find('[role="dialog"]').exists()).toBe(false)
  await search.setValue('')
  // 数量未知的商品始终排在最后，切回默认排序后恢复原来的顺序。
  const sort = view.findAllComponents(AppSelect).find((item) => item.props('ariaLabel') === '库存排序')!
  for (const order of ['low', 'high']) {
    sort.vm.$emit('update:modelValue', order)
    await flushPromises()
    expect(view.get('.inventory-row').text()).toContain(order === 'low' ? 'ITEM-23' : 'ITEM-1')
    await view.get('button[aria-label="下一页"]').trigger('click')
    expect(view.findAll('.inventory-row').at(-1)!.get('.app-copy-text').text()).toBe('ITEM-2')
  }
  sort.vm.$emit('update:modelValue', 'original')
  await flushPromises()
  expect(view.findAll('.inventory-row')[1]!.get('.app-copy-text').text()).toBe('ITEM-2')
  const filter = view.findAllComponents(AppSelect).find((item) => item.props('ariaLabel') === '库存状态')!
  filter.vm.$emit('update:modelValue', 'empty')
  await flushPromises()
  expect(view.findAll('.inventory-row')).toHaveLength(1)
  expect(view.get('.quantity-available dd').classes()).toContain('is-empty')
  const filterBar = view.getComponent(AppResponsiveFilterBar)
  expect(filterBar.props('activeFilterCount')).toBe(1)
  expect(filterBar.props('canReset')).toBe(true)
  filterBar.vm.$emit('reset')
  await flushPromises()
  expect(view.findAll('.inventory-row')).toHaveLength(20)
  expect(request.get.mock.calls.filter(([url]) => url === '/inventory/stock/')).toHaveLength(1)
  await view.get('button[aria-label="刷新库存"]').trigger('click')
  await flushPromises()
  expect(request.get.mock.calls.filter(([url]) => url === '/inventory/stock/')).toHaveLength(2)
  view.unmount()

  // 手机端走真实的公共筛选栏和弹窗开关。
  vi.stubGlobal('matchMedia', () => ({
    matches: true, addEventListener: () => undefined, removeEventListener: () => undefined,
  }))
  const mobile = mount(IntegrationStockView, {
    global: {
      plugins: [pinia],
      stubs: { AppModal: { props: ['modelValue', 'title'],
        template: '<section v-if="modelValue" role="dialog" :aria-label="title"><slot /><slot name="footer" /></section>' } },
    },
  })
  try {
    await flushPromises()
    await mobile.get('[aria-label="卡片视图"]').trigger('click')
    expect(mobile.get('.inventory-row').classes()).toContain('app-data-grid')
    await mobile.get('.inventory-row .app-data-trigger').trigger('click')
    expect(mobile.get('[aria-label="商品详情"]').text()).toContain('ITEM-1')
    usePermissionStore(pinia).permissionCodes = []
    await flushPromises()
    expect(mobile.find('[aria-label="商品详情"]').exists()).toBe(false)
    usePermissionStore(pinia).permissionCodes = ['inventory.stock.view', 'integrations.connection.view', 'warehouse.catalog.view']
    await flushPromises()
    await mobile.get('[aria-label="列表视图"]').trigger('click')
    expect(mobile.find('[aria-label="库存状态"]').exists()).toBe(false)
    await mobile.findAll('button').find((button) => button.text() === '库存筛选')!.trigger('click')
    const dialog = mobile.get('[aria-label="库存筛选"][role="dialog"]')
    expect(dialog.find('[aria-label="选择库存仓库"]').exists()).toBe(true)
    const mobileFilter = mobile.findAllComponents(AppSelect).find((item) => item.props('ariaLabel') === '库存状态')!
    mobileFilter.vm.$emit('update:modelValue', 'empty')
    await flushPromises()
    expect(mobile.text()).toContain('库存筛选（1）')
    await dialog.findAll('button').find((button) => button.text() === '重置筛选')!.trigger('click')
    expect(mobile.findAll('.inventory-row')).toHaveLength(20)
  } finally {
    mobile.unmount()
    vi.unstubAllGlobals()
  }
})

it('缺少新版选项权限时提示授权，不向新版接口发请求', () => {
  request.get.mockClear()
  const pinia = createPinia()
  usePermissionStore(pinia).permissionCodes = ['inventory.stock.view']
  const view = mount(InventoryWorkspace, { global: { plugins: [pinia] } })
  expect(view.text()).toContain('请联系管理员授予库存查看、第三方连接查看和仓库清单查看权限。')
  expect(request.get).not.toHaveBeenCalled()
  view.unmount()
})
