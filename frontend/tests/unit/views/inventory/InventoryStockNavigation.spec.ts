// @vitest-environment jsdom

import { flushPromises, shallowMount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { defineComponent } from 'vue'

import AppDataRegion from '@/components/data-display/AppDataRegion.vue'
import AppSelect from '@/components/forms/AppSelect.vue'
import type * as InventoryApi from '@/modules/inventory/api'
import type { InventoryNavigationOption } from '@/modules/inventory/types'
import type * as ProductApi from '@/modules/products/api'
import InventoryManagementView from '@/views/inventory/InventoryManagementView.vue'
import InventoryStockNavigation from '@/views/inventory/components/InventoryStockNavigation.vue'

const api = vi.hoisted(() => ({
  getInventoryStockNavigation: vi.fn<
    (...params: Parameters<typeof InventoryApi.getInventoryStockNavigation>) => Promise<{
      data: {
        level: string
        options: InventoryNavigationOption[]
        unbound_warehouse_count?: number
      }
    }>
  >(),
  getInventoryStock:
    vi.fn<
      (...params: Parameters<typeof InventoryApi.getInventoryStock>) => Promise<typeof stock>
    >(),
  refreshInventoryStock: vi.fn<typeof InventoryApi.refreshInventoryStock>(),
  listInventoryStockSources: vi.fn<typeof InventoryApi.listInventoryStockSources>(),
}))

vi.mock('@/modules/inventory/api', () => api)
vi.mock('@/modules/products/api', () => ({
  getProductList: vi.fn<typeof ProductApi.getProductList>(),
}))
vi.mock('@/stores/permission', () => ({
  usePermissionStore: () => ({
    hasPermission: (permission: string) => permission === 'inventory.view',
  }),
}))
vi.mock('@/composables/useMessage', () => ({
  useMessage: () => ({ error: vi.fn<(message: string) => void>() }),
}))

const snapshot = { id: 5, fetched_at: '2026-11-28T08:41:00+08:00', last_fallback_at: null }
const stock = { data: { snapshot, results: [], count: 0, total_pages: 1 } }

function scopeSelect(view: ReturnType<typeof mountInventoryPage>, label: string) {
  return view
    .findAllComponents(AppSelect)
    .find((option) => option.attributes('aria-label') === `选择库存${label}`)!
}

function mountInventoryPage() {
  return shallowMount(InventoryManagementView, {
    global: {
      stubs: {
        InventoryStockNavigation: false,
        AppResponsiveFilterBar: defineComponent({ template: '<div><slot name="primary" /></div>' }),
      },
      renderStubDefaultSlot: true,
    },
  })
}

beforeEach(() => {
  vi.resetAllMocks()
  api.getInventoryStockNavigation.mockImplementation(
    (params?: { provider_id: number; site_id?: number }) => {
      if (!params)
        return Promise.resolve({
          data: {
            level: 'provider',
            options: [
              { id: 2, name: '元仓' },
              { id: 3, name: '其他服务商' },
            ],
          },
        })
      if (!params.site_id)
        return Promise.resolve({
          data: {
            level: 'site',
            options: [
              { id: 3, name: '泰国' },
              { id: 4, name: '马来西亚' },
            ],
            unbound_warehouse_count: 1,
          },
        })
      return Promise.resolve({
        data: {
          level: 'warehouse',
          options: [
            { id: 2, name: '055' },
            { id: 4, name: '056' },
          ],
        },
      })
    },
  )
  api.getInventoryStock.mockResolvedValue(stock)
})

describe('库存逐级查询', () => {
  it('只通过查询接口逐级选仓，并在切换服务商时清除快照和晚到的库存结果', async () => {
    const page = mountInventoryPage()
    const choose = (label: string, value: string) =>
      scopeSelect(page, label).vm.$emit('update:modelValue', value)
    await flushPromises()
    expect(api.getInventoryStockNavigation).toHaveBeenNthCalledWith(1, undefined)
    choose('服务商', '2')
    await flushPromises()
    expect(api.getInventoryStockNavigation).toHaveBeenNthCalledWith(2, { provider_id: 2 })
    expect(page.text()).toContain('有 1 个仓库尚未绑定站点')
    choose('站点', '3')
    await flushPromises()
    expect(api.getInventoryStockNavigation).toHaveBeenNthCalledWith(3, {
      provider_id: 2,
      site_id: 3,
    })
    expect(api.getInventoryStock).not.toHaveBeenCalled()

    choose('仓库', '2')
    await flushPromises()
    expect(api.getInventoryStock).toHaveBeenCalledWith(
      2,
      expect.objectContaining({ snapshot_id: undefined }),
    )
    expect(page.text()).toContain('快照 5')
    expect(api.refreshInventoryStock).not.toHaveBeenCalled()
    expect(api.listInventoryStockSources).not.toHaveBeenCalled()

    let resolvePrevious!: (value: typeof stock) => void
    api.getInventoryStock.mockReturnValueOnce(
      new Promise((resolve) => {
        resolvePrevious = resolve
      }),
    )
    page.getComponent(AppDataRegion).vm.$emit('retry')
    expect(api.getInventoryStock).toHaveBeenLastCalledWith(
      2,
      expect.objectContaining({ snapshot_id: 5 }),
    )
    choose('服务商', '3')
    await flushPromises()
    expect(scopeSelect(page, '站点').props('modelValue')).toBe('')
    expect(scopeSelect(page, '仓库').props('options')).toEqual([])
    expect(scopeSelect(page, '仓库').props('disabled')).toBe(true)
    expect(page.text()).not.toContain('快照 5')
    resolvePrevious(stock)
    await flushPromises()
    expect(page.text()).not.toContain('快照 5')
    page.unmount()
  })

  it('服务商较多时保留下拉，选中后再读取站点', async () => {
    api.getInventoryStockNavigation.mockResolvedValueOnce({
      data: {
        level: 'provider',
        options: Array.from({ length: 5 }, (_, index) => ({
          id: index + 1,
          name: `服务商 ${index + 1}`,
        })),
      },
    })
    const navigation = shallowMount(InventoryStockNavigation, {
      props: { sourceId: '' },
    })
    await flushPromises()
    const dropdown = navigation.findAllComponents(AppSelect)[0]!
    expect(dropdown.props('options')).toHaveLength(5)
    dropdown.vm.$emit('update:modelValue', '1')
    await flushPromises()
    expect(api.getInventoryStockNavigation).toHaveBeenLastCalledWith({ provider_id: 1 })
    expect(api.getInventoryStock).not.toHaveBeenCalled()
    navigation.unmount()
  })

  it('自动读取唯一仓库的快照并保留三个可用下拉框', async () => {
    api.getInventoryStockNavigation
      .mockResolvedValueOnce({ data: { level: 'provider', options: [{ id: 2, name: '元仓' }] } })
      .mockResolvedValueOnce({
        data: { level: 'site', options: [{ id: 3, name: '泰国' }], unbound_warehouse_count: 1 },
      })
      .mockResolvedValueOnce({ data: { level: 'warehouse', options: [{ id: 2, name: '055' }] } })
    const page = mountInventoryPage()
    expect(page.getComponent(AppDataRegion).props('loading')).toBe(true)
    await flushPromises()

    expect(api.getInventoryStockNavigation.mock.calls).toEqual([
      [undefined],
      [{ provider_id: 2 }],
      [{ provider_id: 2, site_id: 3 }],
    ])
    for (const [label, value] of [
      ['服务商', '2'],
      ['站点', '3'],
      ['仓库', '2'],
    ] as const) {
      const dropdown = scopeSelect(page, label)
      expect(dropdown.props('disabled')).toBe(false)
      expect(dropdown.props('modelValue')).toBe(value)
      expect(dropdown.props('options')).toHaveLength(1)
    }
    expect(page.text()).toContain('有 1 个仓库尚未绑定站点')
    expect(api.getInventoryStock).toHaveBeenCalledWith(
      2,
      expect.objectContaining({ snapshot_id: undefined }),
    )
    expect(page.text()).toContain('快照 5')
    expect(api.refreshInventoryStock).not.toHaveBeenCalled()
    page.unmount()
  })
})
