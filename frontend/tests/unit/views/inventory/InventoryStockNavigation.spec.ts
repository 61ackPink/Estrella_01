// @vitest-environment jsdom

import { flushPromises, shallowMount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterAll, beforeEach, describe, expect, it, vi } from 'vitest'
import { defineComponent } from 'vue'

import AppDataRegion from '@/components/data-display/AppDataRegion.vue'
import AppBatchModeButton from '@/components/actions/AppBatchModeButton.vue'
import AppButton from '@/components/actions/AppButton.vue'
import AppRefreshButton from '@/components/actions/AppRefreshButton.vue'
import AppDataState from '@/components/data-display/AppDataState.vue'
import AppPagination from '@/components/data-display/AppPagination.vue'
import AppSearchInput from '@/components/forms/AppSearchInput.vue'
import AppSelect from '@/components/forms/AppSelect.vue'
import AppTabs from '@/components/navigation/AppTabs.vue'
import AppViewSwitch from '@/components/navigation/AppViewSwitch.vue'
import { downloadBlob } from '@/api/file'
import { useMessage } from '@/composables/useMessage'
import type * as InventoryApi from '@/modules/inventory/api'
import type {
  InventoryErpProductDetail,
  InventoryLiveStockPage,
  InventoryNavigationOption,
} from '@/modules/inventory/types'
import { usePermissionStore } from '@/stores/permission'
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
  getInventoryLiveStock: vi.fn<typeof InventoryApi.getInventoryLiveStock>(),
  getInventoryErpProductDetail: vi.fn<typeof InventoryApi.getInventoryErpProductDetail>(),
  exportInventoryStockPage: vi.fn<typeof InventoryApi.exportInventoryStockPage>(),
}))

vi.mock('@/modules/inventory/api', () => api)
vi.mock('@/modules/rbac/api', () => ({}))
vi.mock('@/api/file', () => ({ downloadBlob: vi.fn<typeof downloadBlob>() }))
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

function mountInventoryPage(permissionCodes: string[] = [], isRoot = false) {
  const pinia = createPinia()
  usePermissionStore(pinia).$patch({ permissionCodes, isRoot })
  return shallowMount(InventoryManagementView, {
    global: {
      plugins: [pinia],
      stubs: {
        AppButton: false,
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

  it.each([['inventory.view'], ['inventory.export_stock']])(
    '普通角色只有 %s 时不显示导出',
    async (permission) => {
      mockSingleWarehouse()
      const view = mountInventoryPage([permission])
      await flushPromises()
      expect(view.text()).not.toContain('导出当前页')
      view.unmount()
    },
  )

  it('只导出已成功加载的页和已提交 SKU，导出失败可重试', async () => {
    mockSingleWarehouse()
    const view = mountInventoryPage(['inventory.view', 'inventory.export_stock'])
    const exportButton = view.get('.inventory-actions button.app-button')
    expect(exportButton.attributes('disabled')).toBeDefined()
    await flushPromises()

    let resolveStock!: (response: typeof liveStock) => void
    api.getInventoryLiveStock.mockReturnValueOnce(
      new Promise((resolve) => {
        resolveStock = resolve
      }),
    )
    const search = view.getComponent(AppSearchInput)
    search.vm.$emit('update:modelValue', ' ITEM-001 ')
    search.vm.$emit('search', ' ITEM-001 ')
    await flushPromises()
    expect(exportButton.attributes('disabled')).toBeDefined()
    await exportButton.trigger('click')
    expect(api.exportInventoryStockPage).not.toHaveBeenCalled()
    resolveStock(liveStock)
    await flushPromises()

    api.getInventoryLiveStock.mockResolvedValueOnce({
      ...liveStock,
      data: { ...liveStock.data, page: 2 },
    })
    view.getComponent(AppPagination).vm.$emit('change', 2)
    await flushPromises()
    search.vm.$emit('update:modelValue', '未提交的 SKU')
    api.exportInventoryStockPage.mockRejectedValueOnce(erpTimeout)
    await exportButton.trigger('click')
    await flushPromises()
    expect(useMessage().messages.value[0]?.text).toBe('元仓接口请求超时。')
    expect(exportButton.attributes('disabled')).toBeUndefined()
    const blob = new Blob(['workbook'])
    api.exportInventoryStockPage.mockResolvedValueOnce({ blob, filename: 'stock.xlsx' })
    await exportButton.trigger('click')
    await flushPromises()
    expect(api.exportInventoryStockPage).toHaveBeenCalledTimes(2)
    for (const call of api.exportInventoryStockPage.mock.calls) {
      expect(call).toEqual([
        2,
        { page: 2, page_size: 20, external_sku: 'ITEM-001' },
        expect.any(AbortSignal),
      ])
    }
    expect(downloadBlob).toHaveBeenCalledExactlyOnceWith(blob, 'stock.xlsx')
    view.unmount()
  })

  it('根管理员可导出，禁止重复请求并且切仓后忽略旧文件', async () => {
    mockSingleWarehouse()
    const view = mountInventoryPage([], true)
    await flushPromises()
    const button = view.getComponent(AppButton)
    let resolveExport!: (
      result: Awaited<ReturnType<typeof InventoryApi.exportInventoryStockPage>>,
    ) => void
    api.exportInventoryStockPage.mockReturnValueOnce(
      new Promise((resolve) => {
        resolveExport = resolve
      }),
    )
    button.vm.$emit('click')
    button.vm.$emit('click')
    expect(api.exportInventoryStockPage).toHaveBeenCalledTimes(1)
    await flushPromises()
    expect(button.props('loading')).toBe(true)
    view.getComponent(InventoryStockNavigation).vm.$emit('update:sourceId', '4')
    expect(api.exportInventoryStockPage.mock.lastCall?.[2]?.aborted).toBe(true)
    resolveExport({ blob: new Blob(), filename: 'obsolete.xlsx' })
    await flushPromises()
    expect(downloadBlob).not.toHaveBeenCalled()
    view.unmount()
  })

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
    expect(page.text()).toContain('ERP 测试商品')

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

  it('实时翻页和精确 SKU 查询，刷新失败保留查询参数供重试', async () => {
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
    page.unmount()
  })
})
