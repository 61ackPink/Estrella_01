// @vitest-environment jsdom

import { flushPromises, shallowMount } from '@vue/test-utils'
import { afterAll, beforeEach, describe, expect, it, vi } from 'vitest'
import { defineComponent } from 'vue'

import AppDataRegion from '@/components/data-display/AppDataRegion.vue'
import AppBatchModeButton from '@/components/actions/AppBatchModeButton.vue'
import AppIconButton from '@/components/actions/AppIconButton.vue'
import AppItemActionSlot from '@/components/actions/AppItemActionSlot.vue'
import AppStatusBadge from '@/components/data-display/AppStatusBadge.vue'
import AppSelect from '@/components/forms/AppSelect.vue'
import AppViewSwitch from '@/components/navigation/AppViewSwitch.vue'
import type * as InventoryApi from '@/modules/inventory/api'
import type { InventoryNavigationOption, InventoryStockRecord } from '@/modules/inventory/types'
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
    hasPermission: (permission: string) =>
      ['inventory.view', 'inventory.export_excel'].includes(permission),
  }),
}))
vi.mock('@/composables/useMessage', () => ({
  useMessage: () => ({ error: vi.fn<(message: string) => void>() }),
}))

const snapshot = { id: 5, fetched_at: '2026-11-28T08:41:00+08:00', last_fallback_at: null }
const stockRecord: InventoryStockRecord = {
  id: 16,
  position: 1,
  external_sku: 'ITEM-001',
  external_site_code: 'TH',
  total: '26',
  available: '24',
  waiting_for_shelf: '2',
  preparing: '0',
  transferring: '0',
  availability_status: 'available',
}
const stock = { data: { snapshot, results: [stockRecord], count: 1, total_pages: 1 } }
const storedValues = new Map<string, string>()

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
        InventoryStockThumbnail: false,
        AppResponsiveFilterBar: defineComponent({
          template: '<div><slot name="primary" /><slot name="tools" /></div>',
        }),
      },
      renderStubDefaultSlot: true,
    },
  })
}

beforeEach(() => {
  vi.resetAllMocks()
  storedValues.clear()
  vi.stubGlobal('localStorage', {
    getItem: (key: string) => storedValues.get(key) ?? null,
    setItem: (key: string, value: string) => storedValues.set(key, value),
  })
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

afterAll(() => vi.unstubAllGlobals())

describe('库存逐级查询', () => {
  function mockSingleWarehouse() {
    api.getInventoryStockNavigation
      .mockResolvedValueOnce({ data: { level: 'provider', options: [{ id: 2, name: '元仓' }] } })
      .mockResolvedValueOnce({
        data: { level: 'site', options: [{ id: 3, name: '泰国' }], unbound_warehouse_count: 1 },
      })
      .mockResolvedValueOnce({ data: { level: 'warehouse', options: [{ id: 2, name: '055' }] } })
  }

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
    mockSingleWarehouse()
    const page = mountInventoryPage()
    expect(page.getComponent(AppDataRegion).props('loading')).toBe(true)
    expect(page.getComponent(AppDataRegion).props('scrollable')).toBe(true)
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

  it('切换视图时保留勾选，卡片在同一操作位切换状态和勾选', async () => {
    mockSingleWarehouse()
    const page = mountInventoryPage()
    await flushPromises()
    const requests = api.getInventoryStock.mock.calls.length
    expect(page.get('.stock-list').classes()).toContain('is-list')
    expect(page.get('.inventory-columns').text()).toContain('可用库存')
    const columns = page.get('.inventory-columns').element.childElementCount
    expect(page.findComponent(AppItemActionSlot).exists()).toBe(false)

    page.getComponent(AppBatchModeButton).vm.$emit('click')
    await flushPromises()
    const selection = page.getComponent(AppIconButton)
    const actionSlot = page.getComponent(AppItemActionSlot)
    expect(actionSlot.props('viewMode')).toBe('list')
    expect(actionSlot.element.contains(selection.element)).toBe(true)
    expect(actionSlot.element.contains(page.getComponent(AppStatusBadge).element)).toBe(false)
    expect(page.get('.inventory-columns').element.childElementCount).toBe(columns)
    await selection.trigger('click')
    expect(selection.attributes('aria-pressed')).toBe('true')

    page.getComponent(AppViewSwitch).vm.$emit('update:modelValue', 'grid')
    await flushPromises()
    expect(page.get('.stock-list').classes()).toContain('is-grid')
    const cardSlot = page.getComponent(AppItemActionSlot)
    expect(cardSlot.props('viewMode')).toBe('grid')
    expect(page.findComponent(AppStatusBadge).exists()).toBe(false)
    expect(page.find('.inventory-columns').exists()).toBe(false)
    expect(page.getComponent(AppIconButton).attributes('aria-pressed')).toBe('true')
    expect(window.localStorage.getItem('estrella.inventory-management.view-mode')).toBe('grid')
    expect(api.getInventoryStock).toHaveBeenCalledTimes(requests)

    page.getComponent(AppBatchModeButton).vm.$emit('click')
    await flushPromises()
    expect(page.getComponent(AppItemActionSlot).element).toBe(cardSlot.element)
    expect(cardSlot.element.contains(page.getComponent(AppStatusBadge).element)).toBe(true)
    expect(cardSlot.findComponent(AppIconButton).exists()).toBe(false)
    page.unmount()
  })

  it('列表和卡片均展示库存缩略图，缺图或加载失败时显示占位', async () => {
    mockSingleWarehouse()
    const imageUrl = '/media/stock/item-001.webp'
    api.getInventoryStock.mockResolvedValueOnce({
      data: {
        ...stock.data,
        results: [
          { ...stockRecord, image_url: imageUrl },
          { ...stockRecord, id: 17, external_sku: 'ITEM-002' },
        ],
        count: 2,
      },
    })
    const page = mountInventoryPage()
    await flushPromises()
    expect(page.get('.stock-product .stock-thumbnail img').attributes('src')).toBe(imageUrl)

    page.getComponent(AppViewSwitch).vm.$emit('update:modelValue', 'grid')
    await flushPromises()
    const [withImage, noImage] = page.findAll('.stock-thumbnail')
    const image = withImage!.get('img')
    expect(image.attributes('src')).toBe(imageUrl)
    expect(noImage!.find('img').exists()).toBe(false)
    expect(noImage!.find('.bi-image').exists()).toBe(true)
    await image.trigger('error')
    expect(withImage!.find('img').exists()).toBe(false)
    expect(withImage!.find('.bi-image').exists()).toBe(true)
    page.unmount()
  })
})
