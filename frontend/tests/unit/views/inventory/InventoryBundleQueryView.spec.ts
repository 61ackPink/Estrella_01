// 使用模拟接口验证组合查询的默认仓、分页、换仓和失败重试。

import { flushPromises, mount } from '@vue/test-utils'
import axios from 'axios'
import { createPinia, setActivePinia } from 'pinia'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import AppSelect from '@/components/forms/AppSelect.vue'
import {
  getInventoryBundleDetail,
  getInventoryBundles,
  getInventoryConnectionOptions,
  getInventoryWarehouseOptions,
} from '@/modules/inventory/api'
import type { InventoryBundleDetail, InventoryBundlePage } from '@/modules/inventory/types'
import { pageComponentRegistry } from '@/router/pageComponents'
import { usePermissionStore } from '@/stores/permission'
import InventoryBundleQueryView from '@/views/inventory/InventoryBundleQueryView.vue'
import InventoryWarehouseFilters from '@/views/inventory/InventoryWarehouseFilters.vue'

vi.mock('@/config/app', () => ({ appConfig: { apiBaseUrl: 'http://localhost' } }))
vi.mock('@/composables/useCurrentUser', () => ({
  useCurrentUser: () => ({ isLoaded: { value: true }, isAuthenticated: { value: true } }),
}))
vi.mock('@/modules/inventory/api', () => ({
  getInventoryBundleDetail: vi.fn<typeof getInventoryBundleDetail>(),
  getInventoryBundles: vi.fn<typeof getInventoryBundles>(),
  getInventoryConnectionOptions: vi.fn<typeof getInventoryConnectionOptions>(),
  getInventoryWarehouseOptions: vi.fn<typeof getInventoryWarehouseOptions>(),
}))

const accounts = vi.mocked(getInventoryConnectionOptions)
const warehouses = vi.mocked(getInventoryWarehouseOptions)
const bundles = vi.mocked(getInventoryBundles)
const bundleDetail = vi.mocked(getInventoryBundleDetail)
const bundleImage = 'https://example.test/bundle.jpg'
const firstWarehouse = { warehouse_code: '055', name: 'YCTH-FULIN', site_code: 'TH' }
const secondWarehouse = { warehouse_code: '008', name: '马来西亚仓', site_code: 'MY' }
const defaultWarehouseOptions = {
  connection_id: 1,
  warehouses: [firstWarehouse, secondWarehouse],
  synced_at: '2026-12-03T11:00:00+08:00',
  default_site_code: 'TH',
  default_warehouse_code: '055',
}

/** 构造模拟的两页结果，保留后端给出的 0 套和子件用量。 */
function pageResponse(page = 1, overrides: Partial<InventoryBundlePage> = {}) {
  const size = overrides.page_size ?? 20
  const count = overrides.count ?? 33
  const start = (page - 1) * size
  return {
    code: 200,
    message: '',
    data: {
      connection_id: 1,
      warehouse: firstWarehouse,
      fetched_at: '2026-12-03T11:00:00+08:00',
      count: 33,
      total_pages: 2,
      page_size: 20,
      page,
      results: Array.from({ length: Math.min(size, count - start) }, (_, offset) => ({
        bundle_id: start + offset + 1,
        external_id: String(start + offset + 1),
        bundle_sku: `SET-${start + offset + 1}`,
        name: `组合 ${start + offset + 1}`,
        image_url: offset === 0 ? bundleImage : null,
        required_quantities: { 'A-055': 2, 'B-008': 3 },
        available_quantity: offset,
      })),
      ...overrides,
    },
  }
}

/** 模拟组合主图、有图和无图子商品，以及当前仓零库存。 */
function detailResponse(overrides: Partial<InventoryBundleDetail> = {}) {
  return {
    code: 200,
    message: '',
    data: {
      ...pageResponse().data.results[0]!,
      connection_id: 1,
      warehouse: firstWarehouse,
      fetched_at: '2026-12-03T11:00:00+08:00',
      items: [
        { customer_sku: 'A-055', image_url: 'https://example.test/item.jpg', required_quantity: 2, available_quantity: 5 },
        { customer_sku: 'B-008', image_url: null, required_quantity: 3, available_quantity: 0 },
      ],
      ...overrides,
    },
  }
}

/** 挂载实际组合列表和公共下拉，测试中直接展开筛选栏。 */
function mountPage(permissionCodes = ['inventory_bundles.view']) {
  const pinia = createPinia()
  usePermissionStore(pinia).permissionCodes = permissionCodes
  return mount(InventoryBundleQueryView, {
    global: {
      plugins: [pinia],
      stubs: {
        Teleport: true,
        AppResponsiveFilterBar: { template: '<div><slot name="filters"/><slot name="tools"/></div>' },
        AppModal: { props: ['modelValue', 'title'],
          template: '<section v-if="modelValue" role="dialog" :aria-label="title"><slot/></section>' },
      },
    },
  })
}

describe('组合库存查询', () => {
  beforeEach(() => {
    accounts.mockReset().mockResolvedValue({
      code: 200, message: '',
      data: {
        connections: [
          { id: 1, name: '元仓主账号', provider_code: 'yc' },
          { id: 2, name: '元仓备用账号', provider_code: 'yc' },
        ],
        default_connection_id: 1,
      },
    })
    warehouses.mockReset().mockResolvedValue({
      code: 200, message: '', data: defaultWarehouseOptions,
    })
    bundles.mockReset()
    bundleDetail.mockReset()
  })

  it('进入默认 055 仓，服务端分页展示 20 和 13 条，刷新仍请求当前页', async () => {
    bundles.mockResolvedValueOnce(pageResponse()).mockResolvedValue(pageResponse(2))
    const view = mountPage()
    expect(view.text()).toContain('正在读取组合数据')
    await flushPromises()
    expect(bundles).toHaveBeenNthCalledWith(1, {
      connection_id: 1, warehouse_code: '055', page: 1, page_size: 20,
    })
    expect(view.get('.bundle-row').text()).toContain('SET-1')
    expect(view.get('.bundle-row').text()).not.toContain('每套子件用量')
    expect(view.get('.bundle-quantity dd').text()).toBe('0')
    expect(view.findAll('.bundle-row')).toHaveLength(20)
    await view.get('button[aria-label="下一页"]').trigger('click')
    await flushPromises()
    expect(view.findAll('.bundle-row')).toHaveLength(13)
    expect(view.text()).toContain('显示 21-33，共 33 条组合')
    await view.get('button[aria-label="刷新组合"]').trigger('click')
    await flushPromises()
    for (const call of [2, 3]) {
      expect(bundles).toHaveBeenNthCalledWith(call, {
        connection_id: 1, warehouse_code: '055', page: 2, page_size: 20,
      })
    }
    view.unmount()
  })

  it('切仓从第一页开始并忽略迟到结果，换账号立即清除仓库选择', async () => {
    let finishOld!: (response: ReturnType<typeof pageResponse>) => void
    bundles.mockResolvedValueOnce(pageResponse())
      .mockReturnValueOnce(new Promise((resolve) => { finishOld = resolve }))
      .mockResolvedValueOnce(pageResponse(1, { warehouse: secondWarehouse, count: 0, results: [], total_pages: 1 }))
    warehouses.mockResolvedValueOnce({ code: 200, message: '', data: defaultWarehouseOptions })
      .mockResolvedValueOnce({
        code: 200, message: '',
        data: { ...defaultWarehouseOptions, connection_id: 2, default_warehouse_code: null, warehouses: [secondWarehouse] },
      })
    const view = mountPage()
    await flushPromises()
    await view.get('button[aria-label="下一页"]').trigger('click')
    const filters = view.getComponent(InventoryWarehouseFilters)
    filters.vm.$emit('change-warehouse', '008')
    await flushPromises()
    expect(bundles).toHaveBeenLastCalledWith({
      connection_id: 1, warehouse_code: '008', page: 1, page_size: 20,
    })
    expect(view.text()).toContain('该仓暂无组合商品')
    finishOld(pageResponse(2))
    await flushPromises()
    expect(view.findAll('.bundle-row')).toHaveLength(0)
    filters.vm.$emit('change-connection', '2')
    await flushPromises()
    expect(filters.props('warehouseCode')).toBe('')
    expect(view.text()).toContain('请选择仓库查看组合')
    expect(bundles).toHaveBeenCalledTimes(3)
    view.unmount()
  })

  it('读取失败显示后端提示，可重试并使用新页大小查询第一页', async () => {
    bundles.mockRejectedValueOnce(new axios.AxiosError('读取失败', undefined, undefined, undefined, {
      status: 502, data: { errors: { message: '元仓暂不可用。' } },
    } as import('axios').AxiosResponse)).mockResolvedValue(pageResponse())
    const view = mountPage()
    await flushPromises()
    expect(view.text()).toContain('元仓暂不可用。')
    await view.findAll('button').find((button) => button.text() === '重新加载')!.trigger('click')
    await flushPromises()
    expect(view.findAll('.bundle-row')).toHaveLength(20)
    const size = view.findAllComponents(AppSelect).find((select) => select.props('ariaLabel') === '每页组合条数')!
    size.vm.$emit('update:modelValue', '50')
    await flushPromises()
    expect(bundles).toHaveBeenLastCalledWith({
      connection_id: 1, warehouse_code: '055', page: 1, page_size: 50,
    })
    view.unmount()
  })

  it('仅有库存查看权限时，组合页不显示且不请求任何数据', async () => {
    const registration = pageComponentRegistry['inventory-bundle-query']!
    expect(registration.permissionCode).toBe('inventory_bundles.view')
    expect(await registration.component()).toHaveProperty('default', InventoryBundleQueryView)
    const view = mountPage(['inventory.view'])
    await flushPromises()
    expect(view.text()).toContain('当前账号没有组合查看权限。')
    for (const request of [accounts, warehouses, bundles, bundleDetail]) expect(request).not.toHaveBeenCalled()
    view.unmount()
  })

  it('组合角色能进入组合路由，只有库存权限时直达地址也会被挡回去', async () => {
    const { default: router } = await import('@/router')
    const permission = usePermissionStore(setActivePinia(createPinia()))
    const bundlePage = {
      id: 1, name: '组合查询', code: 'overseas_warehouse_bundles', page_type: 'page' as const,
      page_type_label: '页面', parent_id: null, route_path: '/overseas-warehouse/bundles',
      icon: 'box-seam', component_key: 'inventory-bundle-query', sort_order: 3,
      is_visible: true, is_active: true, children: [],
    }
    const inventoryPage = {
      ...bundlePage, id: 2, name: '库存查询', code: 'overseas_warehouse_inventory',
      route_path: '/overseas-warehouse/inventory', component_key: 'inventory-query',
    }
    permission.isLoaded = true
    permission.pages = [bundlePage]
    permission.permissionCodes = ['inventory_bundles.view']
    await router.push(bundlePage.route_path)
    expect(router.currentRoute.value.name).toBe('managed-page-overseas_warehouse_bundles')

    await router.push({ name: 'admin' })
    permission.pages = [inventoryPage]
    permission.permissionCodes = ['inventory.view']
    await router.push(bundlePage.route_path)
    expect(router.currentRoute.value.name).toBe('admin')
    await router.push(inventoryPage.route_path)
    expect(router.currentRoute.value.name).toBe('managed-page-overseas_warehouse_inventory')

    // 即使菜单树包含组合页，只有库存操作权限也打不开组合路由。
    permission.pages = [inventoryPage, bundlePage]
    await router.push(bundlePage.route_path)
    expect(router.currentRoute.value.name).toBe('admin')
  })

  it('卡片和列表都显示图片，卡片每页条数随列数变化', async () => {
    const originalWidth = Object.getOwnPropertyDescriptor(window, 'innerWidth')!
    let width = 1920
    Object.defineProperty(window, 'innerWidth', { configurable: true, get: () => width })
    bundles.mockImplementation(async ({ page, page_size }) => pageResponse(page, { page_size }))
    const view = mountPage()
    try {
      await flushPromises()
      await view.get('button[aria-label="列表视图"]').trigger('click')
      await flushPromises()
      const rows = view.findAll('.bundle-row')
      const image = rows[0]!.get('img')
      expect(image.attributes()).toMatchObject({ src: bundleImage, loading: 'lazy' })
      expect(rows[1]!.find('.bi-image').exists()).toBe(true)
      expect(rows[0]!.get('.bundle-quantity dd').classes()).not.toContain('has-stock')
      expect(rows[1]!.get('.bundle-quantity dd').classes()).toContain('has-stock')
      await image.trigger('error')
      expect(rows[0]!.find('img').exists()).toBe(false)
      expect(rows[0]!.find('.bi-image').exists()).toBe(true)
      await view.get('button[aria-label="卡片视图"]').trigger('click')
      await flushPromises()
      expect(view.get('.bundle-list').attributes('style')).toContain('--card-columns: 7')
      expect(view.findAll('.bundle-row')).toHaveLength(21)
      expect(bundles).toHaveBeenLastCalledWith({ connection_id: 1, warehouse_code: '055', page: 1, page_size: 21 })
      const size = view.findAllComponents(AppSelect).find((select) => select.props('ariaLabel') === '每页组合条数')!
      expect(size.props('options').map((option) => option.value)).toEqual(['14', '21', '42'])
      bundleDetail.mockResolvedValueOnce(detailResponse())
      await view.get('.bundle-row .bundle-detail-trigger').trigger('click')
      await flushPromises()
      expect(view.get('[role="dialog"]').text()).toContain('组合 1')
      width = 393
      window.dispatchEvent(new Event('resize'))
      await flushPromises()
      expect(view.get('.bundle-list').attributes('style')).toContain('--card-columns: 2')
      expect(bundles).toHaveBeenLastCalledWith({ connection_id: 1, warehouse_code: '055', page: 1, page_size: 12 })
      await view.get('button[aria-label="列表视图"]').trigger('click')
      await flushPromises()
      expect(view.findAll('.bundle-row')).toHaveLength(20)
    } finally {
      view.unmount()
      Object.defineProperty(window, 'innerWidth', originalWidth)
    }
  })

  it('搜索读取全仓分页，套数筛选复用已读取的数据', async () => {
    const sample = pageResponse().data.results[0]!
    const firstBatch = Array.from({ length: 100 }, (_, index) => ({
      ...sample, bundle_id: index + 1, bundle_sku: `SET-${index + 1}`,
    }))
    const last = { ...sample, bundle_id: 101, bundle_sku: 'SET-101', name: '第二批礼盒', available_quantity: 5 }
    const pagination = { count: 101, total_pages: 2, page_size: 100 }
    bundles.mockResolvedValueOnce(pageResponse(1, { count: 101, total_pages: 6 }))
      .mockResolvedValueOnce(pageResponse(1, { ...pagination, results: firstBatch }))
      .mockResolvedValueOnce(pageResponse(2, { ...pagination, results: [last] }))
    const view = mountPage()
    await flushPromises()
    const search = view.get('input[aria-label="搜索组合 SKU 或名称"]')
    await search.setValue(' set-101 ')
    await flushPromises()
    for (const page of [1, 2]) {
      expect(bundles).toHaveBeenNthCalledWith(page + 1, {
        connection_id: 1, warehouse_code: '055', page, page_size: 100,
      })
    }
    expect(view.get('.bundle-row').text()).toContain('第二批礼盒')
    expect(view.findAll('.bundle-row')).toHaveLength(1)
    const select = view.findAllComponents(AppSelect).find((item) => item.props('ariaLabel') === '可用套数')!
    select.vm.$emit('update:modelValue', 'unavailable')
    await flushPromises()
    expect(view.text()).toContain('没有符合条件的组合')
    await search.setValue('')
    await flushPromises()
    expect(view.findAll('.bundle-row')).toHaveLength(20)
    expect(view.text()).toContain('共 100 条组合')
    select.vm.$emit('update:modelValue', 'available')
    await flushPromises()
    expect(view.findAll('.bundle-row')).toHaveLength(1)
    expect(view.get('.bundle-quantity dd').text()).toBe('5')
    expect(bundles).toHaveBeenCalledTimes(3)
    view.unmount()
  })

  it('详情在 055 仓按组合 ID 读取，失败可重试，零套和零库存原样显示', async () => {
    bundles.mockResolvedValueOnce(pageResponse())
    let failRequest!: (reason: Error) => void
    bundleDetail.mockReturnValueOnce(new Promise((_, reject) => { failRequest = reject }))
      .mockResolvedValueOnce(detailResponse())
    const view = mountPage()
    await flushPromises()
    await view.get('button[aria-label="查看详情：SET-1"]').trigger('click')
    expect(view.get('[role="dialog"]').text()).toContain('正在读取组合详情')
    failRequest(new axios.AxiosError('读取失败', undefined, undefined, undefined, {
      status: 502, data: { errors: { message: '组合库存暂不可用。' } },
    } as import('axios').AxiosResponse))
    await flushPromises()
    const dialog = view.get('[role="dialog"]')
    expect(dialog.text()).toContain('组合库存暂不可用。')
    await dialog.get('button').trigger('click')
    await flushPromises()
    for (const call of [1, 2]) {
      expect(bundleDetail).toHaveBeenNthCalledWith(call, {
        connection_id: 1, warehouse_code: '055', bundle_id: 1,
      })
    }
    expect(dialog.text()).toContain('组合 1')
    expect(dialog.text()).toContain('SET-1')
    expect(dialog.get('.bundle-detail-thumbnail img').attributes('src')).toBe(bundleImage)
    expect(dialog.get('.bundle-detail-quantity dd').text()).toBe('0')
    const firstItem = dialog.findAll('.bundle-item')[0]!
    const secondItem = dialog.findAll('.bundle-item')[1]!
    expect(firstItem.findAll('dd').map((field) => field.text())).toEqual(['2', '5'])
    expect(secondItem.findAll('dd').map((field) => field.text())).toEqual(['3', '0'])
    expect(secondItem.text()).toContain('B-008')
    expect(secondItem.find('.bi-image').exists()).toBe(true)
    await firstItem.get('img').trigger('error')
    expect(firstItem.find('.bi-image').exists()).toBe(true)
    view.unmount()
  })

  it('切仓关闭详情，新请求走新仓，旧详情响应不会覆盖空子商品状态', async () => {
    bundles.mockResolvedValueOnce(pageResponse())
      .mockResolvedValueOnce(pageResponse(1, { warehouse: secondWarehouse }))
    warehouses.mockResolvedValueOnce({ code: 200, message: '', data: defaultWarehouseOptions })
      .mockResolvedValueOnce({
        code: 200, message: '',
        data: { ...defaultWarehouseOptions, connection_id: 2, default_warehouse_code: null },
      })
    let finishOld!: (value: ReturnType<typeof detailResponse>) => void
    bundleDetail.mockReturnValueOnce(new Promise((resolve) => { finishOld = resolve }))
      .mockResolvedValueOnce(detailResponse({
        warehouse: secondWarehouse, name: '新仓组合', items: [], image_url: null,
      }))
    const view = mountPage()
    await flushPromises()
    await view.get('button[aria-label="查看详情：SET-1"]').trigger('click')
    view.getComponent(InventoryWarehouseFilters).vm.$emit('change-warehouse', '008')
    await flushPromises()
    expect(view.find('[role="dialog"]').exists()).toBe(false)
    await view.get('button[aria-label="查看详情：SET-1"]').trigger('click')
    await flushPromises()
    expect(bundleDetail).toHaveBeenLastCalledWith({
      connection_id: 1, warehouse_code: '008', bundle_id: 1,
    })
    finishOld(detailResponse({ name: '旧仓组合' }))
    await flushPromises()
    const dialog = view.get('[role="dialog"]')
    expect(dialog.text()).toContain('新仓组合')
    expect(dialog.text()).not.toContain('旧仓组合')
    expect(dialog.text()).toContain('该组合暂无子商品')
    expect(dialog.find('.bundle-detail-thumbnail .bi-image').exists()).toBe(true)
    view.getComponent(InventoryWarehouseFilters).vm.$emit('change-connection', '2')
    await flushPromises()
    expect(view.find('[role="dialog"]').exists()).toBe(false)
    view.unmount()
  })
})
