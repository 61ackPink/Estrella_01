// @vitest-environment jsdom

import { flushPromises, shallowMount } from '@vue/test-utils'
import { afterAll, beforeEach, describe, expect, it, vi } from 'vitest'
import { defineComponent } from 'vue'

import AppDataRegion from '@/components/data-display/AppDataRegion.vue'
import AppBatchModeButton from '@/components/actions/AppBatchModeButton.vue'
import AppIconButton from '@/components/actions/AppIconButton.vue'
import AppItemActionSlot from '@/components/actions/AppItemActionSlot.vue'
import AppRefreshButton from '@/components/actions/AppRefreshButton.vue'
import AppDataState from '@/components/data-display/AppDataState.vue'
import AppPagination from '@/components/data-display/AppPagination.vue'
import AppStatusBadge from '@/components/data-display/AppStatusBadge.vue'
import AppSearchInput from '@/components/forms/AppSearchInput.vue'
import AppSelect from '@/components/forms/AppSelect.vue'
import AppTabs from '@/components/navigation/AppTabs.vue'
import AppViewSwitch from '@/components/navigation/AppViewSwitch.vue'
import type * as InventoryApi from '@/modules/inventory/api'
import type {
  InventoryErpProductDetail,
  InventoryLiveStockPage,
  InventoryNavigationOption,
  InventoryStockRecord,
} from '@/modules/inventory/types'
import type * as ProductApi from '@/modules/products/api'
import InventoryManagementView from '@/views/inventory/InventoryManagementView.vue'
import InventoryExportDialog from '@/views/inventory/components/InventoryExportDialog.vue'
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
  getInventoryLiveStock: vi.fn<typeof InventoryApi.getInventoryLiveStock>(),
  getInventoryErpProductDetail: vi.fn<typeof InventoryApi.getInventoryErpProductDetail>(),
  exportInventoryStock: vi.fn<typeof InventoryApi.exportInventoryStock>(),
  refreshInventoryStock: vi.fn<typeof InventoryApi.refreshInventoryStock>(),
  listInventoryStockSources: vi.fn<typeof InventoryApi.listInventoryStockSources>(),
}))

vi.mock('@/modules/inventory/api', () => api)
vi.mock('@/api/file', () => ({ downloadBlob: vi.fn<(blob: Blob, filename: string) => void>() }))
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
  useMessage: () => ({
    error: vi.fn<(message: string) => void>(),
    success: vi.fn<(message: string) => void>(),
  }),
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
const liveStock = {
  code: 200,
  message: '',
  data: {
    source_id: 2,
    warehouse_code: '055',
    data_source: 'live',
    fetched_at: '2026-11-29T08:41:00+08:00',
    snapshot_id: null,
    failure_code: null,
    count: 21,
    page: 1,
    page_size: 20,
    total_pages: 2,
    results: [
      {
        external_sku: 'ITEM-001',
        product_name: 'ERP 测试商品',
        image_url: 'https://images.example.com/item-001.webp',
        external_site_code: 'TH',
        total: null,
        available: '0E-8',
        waiting_for_shelf: null,
        preparing: null,
        transferring: '0',
      },
    ],
  } satisfies InventoryLiveStockPage,
}
const erpTimeout = {
  isAxiosError: true,
  response: {
    status: 504,
    data: { errors: { code: 'erp_timeout' }, message: '元仓接口请求超时。' },
  },
}
const erpDetail = {
  code: 200,
  message: '',
  data: {
    product: {
      external_sku: 'ITEM-001',
      name: 'ERP 详情商品',
      english_name: null,
      model: 'TEST',
      unit: '个',
      images: ['https://images.example.com/detail-001.webp'],
      specifications: {
        length: null,
        width: null,
        height: null,
        weight: null,
        package_length: null,
        package_width: null,
        package_height: null,
        package_weight: null,
      },
    },
    product_fetched_at: liveStock.data.fetched_at,
    stock: { ...liveStock.data, fetched_at: '2026-11-29T08:41:01+08:00' },
  } satisfies InventoryErpProductDetail,
}
const storedValues = new Map<string, string>()

function scopeSelect(view: ReturnType<typeof mountInventoryPage>, label: string) {
  return view
    .findAllComponents(AppSelect)
    .find((option) => option.attributes('aria-label') === `选择库存${label}`)!
}

function mountInventoryPage(showLegacyTools = false) {
  return shallowMount(InventoryManagementView, {
    props: { showLegacyTools },
    global: {
      stubs: {
        AppDataRegion: false,
        InventoryStockNavigation: false,
        InventoryStockThumbnail: false,
        InventoryLiveStockStatus: false,
        InventoryErpProductDialog: false,
        AppModal: defineComponent({
          props: { modelValue: Boolean },
          template: '<div v-if="modelValue"><slot /></div>',
        }),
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
  api.getInventoryLiveStock.mockResolvedValue(liveStock)
  api.getInventoryErpProductDetail.mockResolvedValue(erpDetail)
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

  it('只通过查询接口逐级选仓，并在切换服务商时清除旧列表和详情', async () => {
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
    expect(api.getInventoryLiveStock).not.toHaveBeenCalled()

    choose('仓库', '2')
    await flushPromises()
    expect(api.getInventoryLiveStock).toHaveBeenCalledWith(
      2,
      { external_sku: undefined, page: 1, page_size: 20 },
      expect.any(AbortSignal),
    )
    expect(api.getInventoryStock).not.toHaveBeenCalled()
    expect(page.text()).toContain('ERP 测试商品')
    expect(api.refreshInventoryStock).not.toHaveBeenCalled()
    expect(api.listInventoryStockSources).not.toHaveBeenCalled()

    let resolvePrevious!: (value: typeof liveStock) => void
    let resolveDetail!: (value: typeof erpDetail) => void
    api.getInventoryErpProductDetail.mockReturnValueOnce(
      new Promise((resolve) => {
        resolveDetail = resolve
      }),
    )
    await page.get('.stock-detail-trigger').trigger('click')
    expect(api.getInventoryErpProductDetail).toHaveBeenCalledWith(
      2,
      'ITEM-001',
      expect.any(AbortSignal),
    )
    api.getInventoryLiveStock.mockReturnValueOnce(
      new Promise((resolve) => {
        resolvePrevious = resolve
      }),
    )
    page.getComponent(AppDataRegion).vm.$emit('retry')
    const stockSignal = api.getInventoryLiveStock.mock.lastCall?.[2]
    const detailSignal = api.getInventoryErpProductDetail.mock.lastCall?.[2]
    choose('服务商', '3')
    await flushPromises()
    expect(scopeSelect(page, '站点').props('modelValue')).toBe('')
    expect(scopeSelect(page, '仓库').props('options')).toEqual([])
    expect(scopeSelect(page, '仓库').props('disabled')).toBe(true)
    expect(stockSignal?.aborted).toBe(true)
    expect(detailSignal?.aborted).toBe(true)
    expect(page.text()).not.toContain('ERP 测试商品')
    choose('站点', '4')
    await flushPromises()
    api.getInventoryLiveStock.mockResolvedValueOnce({
      ...liveStock,
      data: {
        ...liveStock.data,
        source_id: 4,
        warehouse_code: '056',
        results: [{ ...liveStock.data.results[0]!, product_name: '新仓商品' }],
      },
    })
    choose('仓库', '4')
    await flushPromises()
    expect(page.text()).toContain('新仓商品')
    resolvePrevious(liveStock)
    resolveDetail(erpDetail)
    await flushPromises()
    expect(page.text()).not.toContain('ERP 测试商品')
    expect(page.text()).not.toContain('ERP 详情商品')
    expect(page.text()).toContain('新仓商品')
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

  it('自动读取唯一仓库的实时库存并保留三个可用下拉框', async () => {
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
    expect(api.getInventoryLiveStock).toHaveBeenCalledWith(
      2,
      { external_sku: undefined, page: 1, page_size: 20 },
      expect.any(AbortSignal),
    )
    expect(page.text()).toContain('ERP 测试商品')
    expect(page.get('.available-metric strong').text()).toBe('0')
    expect(page.get('.total-metric strong').text()).toBe('—')
    expect(api.refreshInventoryStock).not.toHaveBeenCalled()
    page.unmount()
  })

  it('切换视图时保留勾选，卡片在同一操作位切换状态和勾选', async () => {
    mockSingleWarehouse()
    const page = mountInventoryPage(true)
    await flushPromises()
    page.getComponent(AppTabs).vm.$emit('update:modelValue', 'stock')
    await flushPromises()
    expect(page.text()).toContain('快照 5')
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

    api.exportInventoryStock.mockResolvedValueOnce({ blob: new Blob(), filename: '055.xlsx' })
    page.getComponent(InventoryExportDialog).vm.$emit('submit', {
      scope: 'selected',
      fields: ['external_sku'],
    })
    await flushPromises()
    expect(api.exportInventoryStock).toHaveBeenCalledWith(
      2,
      expect.objectContaining({ snapshot_id: 5, record_ids: [stockRecord.id] }),
    )

    page.getComponent(AppBatchModeButton).vm.$emit('click')
    await flushPromises()
    expect(page.getComponent(AppItemActionSlot).element).toBe(cardSlot.element)
    expect(cardSlot.element.contains(page.getComponent(AppStatusBadge).element)).toBe(true)
    expect(cardSlot.findComponent(AppIconButton).exists()).toBe(false)
    page.unmount()
  })

  it('日常库存列表和卡片展示 ERP 主图，缺图或加载失败时显示占位', async () => {
    mockSingleWarehouse()
    const row = liveStock.data.results[0]!
    const imageUrl = row.image_url
    api.getInventoryLiveStock.mockResolvedValueOnce({
      ...liveStock,
      data: {
        ...liveStock.data,
        results: [row, { ...row, external_sku: 'ITEM-002', image_url: null }],
        count: 2,
      },
    })
    const page = mountInventoryPage()
    await flushPromises()
    expect(page.findComponent(AppTabs).exists()).toBe(false)
    expect(page.findComponent(AppBatchModeButton).exists()).toBe(false)
    expect(page.findComponent(InventoryExportDialog).exists()).toBe(false)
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

  it('实时翻页和精确 SKU 查询独立于快照，刷新失败保留查询参数供重试', async () => {
    mockSingleWarehouse()
    const page = mountInventoryPage()
    await flushPromises()
    api.getInventoryLiveStock.mockResolvedValueOnce({
      ...liveStock,
      data: { ...liveStock.data, page: 2 },
    })
    page.getComponent(AppPagination).vm.$emit('change', 2)
    await flushPromises()
    expect(api.getInventoryLiveStock).toHaveBeenLastCalledWith(
      2,
      { external_sku: undefined, page: 2, page_size: 20 },
      expect.any(AbortSignal),
    )
    api.getInventoryLiveStock.mockRejectedValueOnce(erpTimeout)
    page.getComponent(AppRefreshButton).vm.$emit('refresh')
    await flushPromises()
    expect(page.getComponent(AppDataState).props('description')).toBe('元仓接口请求超时。')
    expect(page.getComponent(AppDataState).props('actionText')).toBe('重试')
    expect(page.find('.stock-detail-trigger').exists()).toBe(false)
    expect(page.find('time').exists()).toBe(false)
    api.getInventoryLiveStock.mockResolvedValueOnce({
      ...liveStock,
      data: { ...liveStock.data, page: 2 },
    })
    page.getComponent(AppDataState).vm.$emit('action')
    await flushPromises()
    expect(api.getInventoryLiveStock).toHaveBeenLastCalledWith(
      2,
      { external_sku: undefined, page: 2, page_size: 20 },
      expect.any(AbortSignal),
    )
    api.getInventoryLiveStock.mockResolvedValueOnce({
      ...liveStock,
      data: { ...liveStock.data, count: 0, total_pages: 1, results: [] },
    })
    const search = page.getComponent(AppSearchInput)
    search.vm.$emit('update:modelValue', ' ITEM-001 ')
    search.vm.$emit('search', ' ITEM-001 ')
    await flushPromises()
    expect(page.getComponent(AppDataState).props('title')).toBe('暂无库存')
    expect(api.getInventoryLiveStock).toHaveBeenLastCalledWith(
      2,
      { external_sku: 'ITEM-001', page: 1, page_size: 20 },
      expect.any(AbortSignal),
    )
    expect(api.getInventoryStock).not.toHaveBeenCalled()
    page.unmount()
  })

  it('ERP 商品详情失败可重试，成功时展示商品图片和所选仓库的实时库存', async () => {
    mockSingleWarehouse()
    api.getInventoryErpProductDetail.mockRejectedValueOnce(erpTimeout)
    const page = mountInventoryPage()
    await flushPromises()
    await page.get('.stock-detail-trigger').trigger('click')
    await flushPromises()
    const state = page.getComponent(AppDataState)
    expect(state.props('title')).toBe('ERP 商品详情加载失败')
    state.vm.$emit('action')
    await flushPromises()
    expect(api.getInventoryErpProductDetail).toHaveBeenLastCalledWith(
      2,
      'ITEM-001',
      expect.any(AbortSignal),
    )
    expect(page.get('.erp-detail').text()).toContain('ERP 详情商品')
    expect(page.get('.erp-detail img').attributes('src')).toBe(erpDetail.data.product.images[0])
    expect(page.get('.erp-detail').text()).toContain('仓库 055 库存')
    expect(page.get('.erp-detail time').attributes('datetime')).toBe(
      erpDetail.data.stock.fetched_at,
    )
    expect(api.getInventoryStock).not.toHaveBeenCalled()
    page.unmount()
  })
})
