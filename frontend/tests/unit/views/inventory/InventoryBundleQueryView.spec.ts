// 使用模拟接口验证组合查询的默认仓、分页、换仓和失败重试。

import { flushPromises, mount } from '@vue/test-utils'
import axios from 'axios'
import { createPinia } from 'pinia'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import AppSelect from '@/components/forms/AppSelect.vue'
import { getInventoryBundles, getInventoryConnectionOptions, getInventoryWarehouseOptions } from '@/modules/inventory/api'
import type { InventoryBundlePage } from '@/modules/inventory/types'
import { pageComponentRegistry } from '@/router/pageComponents'
import { usePermissionStore } from '@/stores/permission'
import InventoryBundleQueryView from '@/views/inventory/InventoryBundleQueryView.vue'
import InventoryWarehouseFilters from '@/views/inventory/InventoryWarehouseFilters.vue'

vi.mock('@/config/app', () => ({ appConfig: { apiBaseUrl: 'http://localhost' } }))
vi.mock('@/modules/inventory/api', () => ({
  getInventoryBundles: vi.fn<typeof getInventoryBundles>(),
  getInventoryConnectionOptions: vi.fn<typeof getInventoryConnectionOptions>(),
  getInventoryWarehouseOptions: vi.fn<typeof getInventoryWarehouseOptions>(),
}))

const accounts = vi.mocked(getInventoryConnectionOptions)
const warehouses = vi.mocked(getInventoryWarehouseOptions)
const bundles = vi.mocked(getInventoryBundles)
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
  const start = (page - 1) * 20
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
      results: Array.from({ length: Math.min(20, 33 - start) }, (_, offset) => ({
        bundle_id: start + offset + 1,
        external_id: String(start + offset + 1),
        bundle_sku: `SET-${start + offset + 1}`,
        name: `组合 ${start + offset + 1}`,
        required_quantities: { 'A-055': 2, 'B-008': 3 },
        available_quantity: offset,
      })),
      ...overrides,
    },
  }
}

/** 挂载实际组合列表和公共下拉，测试中直接展开筛选栏。 */
function mountPage(allowed = true) {
  const pinia = createPinia()
  usePermissionStore(pinia).permissionCodes = allowed ? ['inventory.view'] : []
  return mount(InventoryBundleQueryView, {
    global: {
      plugins: [pinia],
      stubs: {
        Teleport: true,
        AppResponsiveFilterBar: { template: '<div><slot name="filters"/><slot name="tools"/></div>' },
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
    expect(view.get('.bundle-components').text()).toContain('A-055 × 2')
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

  it('使用库存查看权限登记动态页面，无权限时不请求任何数据', async () => {
    const registration = pageComponentRegistry['inventory-bundle-query']!
    expect(registration.permissionCode).toBe('inventory.view')
    expect(await registration.component()).toHaveProperty('default', InventoryBundleQueryView)
    const view = mountPage(false)
    await flushPromises()
    expect(view.text()).toContain('当前账号没有库存查看权限。')
    for (const request of [accounts, warehouses, bundles]) expect(request).not.toHaveBeenCalled()
    view.unmount()
  })
})
