// 这个文件负责：验收库存页默认进入、切仓、分页、错误和权限。

import { flushPromises, mount } from '@vue/test-utils'
import axios from 'axios'
import { createPinia } from 'pinia'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import AppDataRegion from '@/components/data-display/AppDataRegion.vue'
import AppSelect from '@/components/forms/AppSelect.vue'
import { useMessage } from '@/composables/useMessage'
import {
  getInventoryConnectionOptions,
  getInventoryProductDetail,
  getInventoryStock,
  getInventoryStockAll,
  getInventoryWarehouseOptions,
} from '@/modules/inventory/api'
import type { InventoryStockPage } from '@/modules/inventory/types'
import { pageComponentRegistry } from '@/router/pageComponents'
import { usePermissionStore } from '@/stores/permission'
import InventoryQueryView from '@/views/inventory/InventoryQueryView.vue'

vi.mock('@/config/app', () => ({ appConfig: { apiBaseUrl: 'http://localhost' } }))
vi.mock('@/modules/inventory/api', () => ({
  getInventoryConnectionOptions: vi.fn<typeof getInventoryConnectionOptions>(),
  getInventoryProductDetail: vi.fn<typeof getInventoryProductDetail>(),
  getInventoryWarehouseOptions: vi.fn<typeof getInventoryWarehouseOptions>(),
  getInventoryStock: vi.fn<typeof getInventoryStock>(),
  getInventoryStockAll: vi.fn<typeof getInventoryStockAll>(),
}))

const accounts = vi.mocked(getInventoryConnectionOptions)
const productDetail = vi.mocked(getInventoryProductDetail)
const warehouseList = vi.mocked(getInventoryWarehouseOptions)
const stock = vi.mocked(getInventoryStock)
const allStock = vi.mocked(getInventoryStockAll)
const first = { warehouse_code: '055', name: 'YCTH-FULIN', site_code: 'TH' }
const second = { warehouse_code: '008', name: '元仓马来西亚', site_code: 'MY' }
const syncedAt = '2026-12-01T15:00:00+08:00'
const connections = [
  { id: 1, name: '元仓主账号', provider_code: 'yc' },
  { id: 2, name: '元仓备用账号', provider_code: 'yc' },
]

/** 构造库存接口的分页响应，模拟零值、缺失值和重复 SKU。 */
function result(overrides: Partial<InventoryStockPage> = {}) {
  return {
    code: 200,
    message: '',
    data: {
      connection_id: 1,
      warehouse: first,
      fetched_at: '2026-12-01T10:00:00+08:00',
      page: 1,
      page_size: 20,
      count: 21,
      total_pages: 2,
      results: [
        {
          external_sku: 'SKU-1',
          product_name: '商品 A',
          image_url: 'https://example.test/sku-1.png',
          total_quantity: '10.5',
          available_quantity: '0',
          in_transit_quantity: '0',
          waiting_for_shelf_quantity: null,
        },
        {
          external_sku: 'SKU-1',
          product_name: '商品 B',
          image_url: null,
          total_quantity: '1',
          available_quantity: '1',
          in_transit_quantity: null,
          waiting_for_shelf_quantity: '0',
        },
      ],
      ...overrides,
    },
  }
}

/** 构造只含商品资料的响应，库存数量仍由列表测试数据提供。 */
function detailResult(name: string, sku = 'SKU-1') {
  return {
    code: 200,
    message: '',
    data: {
      customer_sku: sku,
      name,
      images: ['https://example.test/product.png'],
      specifications: {
        length: '20.50', width: '10', height: '5', weight: '0',
        package_length: null, package_width: '15', package_height: '7', package_weight: '120',
      },
    },
  }
}

/** 生成项目请求层能识别的后端错误。 */
function failure(status: number, code: string, message: string) {
  return new axios.AxiosError(message, undefined, undefined, undefined, {
    status,
    data: { errors: { code, message } },
  } as import('axios').AxiosResponse)
}

/** 挂载库存页。测试手机筛选时保留公共筛选栏和弹窗。 */
function mountPage(allowed = true, useMobileFilters = false) {
  const pinia = createPinia()
  const permission = usePermissionStore(pinia)
  permission.permissionCodes = allowed ? ['inventory.view'] : []
  const view = mount(InventoryQueryView, {
    global: {
      plugins: [pinia],
      stubs: {
        Teleport: true,
        ...(!useMobileFilters && {
          AppResponsiveFilterBar: {
            template: '<div><slot name="filters"/><slot name="tools"/></div>',
          },
        }),
      },
    },
  })
  return { view, permission }
}

/** 按控件名称查找下拉框，测试不依赖它在页面上的位置。 */
function findSelect(view: ReturnType<typeof mountPage>['view'], label: string) {
  return view.findAllComponents(AppSelect).find((select) => select.props('ariaLabel') === label)!
}

describe('库存查询', () => {
  beforeEach(() => {
    useMessage().clear()
    productDetail.mockReset()
    accounts.mockReset().mockResolvedValue({
      code: 200,
      message: '',
      data: { connections, default_connection_id: 1 },
    })
    warehouseList.mockReset().mockResolvedValue({
      code: 200,
      message: '',
      data: {
        connection_id: 1,
        warehouses: [first, second],
        synced_at: syncedAt,
        default_site_code: 'TH',
        default_warehouse_code: '055',
      },
    })
    stock.mockReset().mockResolvedValue(result())
    allStock.mockReset().mockResolvedValue(result({ count: 2 }))
  })

  it('点击 055 的库存行后读取商品资料，SKU 原样传入且数量来自点击的行', async () => {
    const sku = ' 055 +/? 中文 '
    const sample = result().data.results[0]!
    allStock.mockResolvedValueOnce(result({
      count: 1,
      results: [{ ...sample, external_sku: sku }],
    }))
    let finishDetail!: (value: ReturnType<typeof detailResult>) => void
    productDetail.mockReturnValueOnce(
      new Promise((resolve) => {
        finishDetail = resolve
      }),
    )
    const { view } = mountPage()
    await flushPromises()
    expect(productDetail).not.toHaveBeenCalled()
    await view.get('.inventory-detail-trigger').trigger('click')
    const dialog = view.get('[role="dialog"]')
    expect(dialog.get('.modal-body').classes()).toContain('is-stable-tall')
    expect(dialog.text()).toContain('正在读取商品资料')
    finishDetail(detailResult('元仓商品资料', sku))
    await flushPromises()
    expect(productDetail).toHaveBeenCalledExactlyOnceWith(1, sku)
    expect(dialog.text()).toContain('元仓商品资料')
    expect(dialog.get('img').attributes('src')).toBe('https://example.test/product.png')
    expect(dialog.get('section[aria-labelledby="inventory-detail-specs"]').text()).toContain('商品长度20.50')
    expect(dialog.get('section[aria-labelledby="inventory-detail-stock"]').findAll('dd').map((item) => item.text()))
      .toEqual(['10.5', '0', '0', '—'])
    expect(allStock).toHaveBeenCalledTimes(1)
    expect(stock).not.toHaveBeenCalled()
    view.unmount()
  })

  it('商品资料失败可以重试，404 时保留库存并提示未找到', async () => {
    productDetail
      .mockRejectedValueOnce(failure(504, 'yc_timeout', '元仓请求超时。'))
      .mockRejectedValueOnce(failure(404, 'product_not_found', '当前连接下没有该商品。'))
    const { view } = mountPage()
    await flushPromises()
    await view.get('.inventory-detail-trigger').trigger('click')
    await flushPromises()
    const dialog = view.get('[role="dialog"]')
    expect(dialog.text()).toContain('元仓请求超时。')
    await dialog.get('.app-data-state button').trigger('click')
    await flushPromises()
    expect(dialog.text()).toContain('未找到商品资料')
    expect(dialog.text()).toContain('当前连接下没有该商品。')
    expect(dialog.text()).toContain('总库存10.5')
    expect(dialog.find('.app-data-state button').exists()).toBe(false)
    expect(productDetail.mock.calls).toEqual([[1, 'SKU-1'], [1, 'SKU-1']])
    expect(allStock).toHaveBeenCalledTimes(1)
    view.unmount()
  })

  it('切仓关闭旧详情，再打开同 SKU 时旧请求不可覆盖新仓详情', async () => {
    const sample = result().data.results[0]!
    let finishOldDetail!: (value: ReturnType<typeof detailResult>) => void
    productDetail.mockReturnValueOnce(
      new Promise((resolve) => { finishOldDetail = resolve }),
    ).mockResolvedValueOnce(detailResult('新仓商品资料'))
    allStock.mockResolvedValueOnce(result({ count: 1, results: [sample] }))
      .mockResolvedValueOnce(result({
        warehouse: second, count: 1, results: [{ ...sample, total_quantity: '8' }],
      }))
    const { view } = mountPage()
    await flushPromises()
    await view.get('.inventory-detail-trigger').trigger('click')
    findSelect(view, '选择库存仓库').vm.$emit('update:modelValue', '008')
    await flushPromises()
    expect(view.find('[role="dialog"]').exists()).toBe(false)

    await view.get('.inventory-detail-trigger').trigger('click')
    await flushPromises()
    finishOldDetail(detailResult('旧仓商品资料'))
    await flushPromises()
    const dialog = view.get('[role="dialog"]')
    expect(dialog.text()).toContain('新仓商品资料')
    expect(dialog.text()).toContain('总库存8')
    expect(dialog.text()).not.toContain('旧仓商品资料')
    expect(allStock).toHaveBeenCalledTimes(2)
    view.unmount()
  })

  it('按整仓明细统计，切换视图不请求后端，手动刷新保留旧内容直到新结果到达', async () => {
    const { view } = mountPage()
    await flushPromises()
    const stats = view.get('[aria-label="整仓库存明细统计"]')
    expect(stats.get('dl').text()).toBe('商品总数2可用1缺货1在途0')
    expect(useMessage().messages.value.find((item) => !item.leaving)).toBeUndefined()
    expect(
      view.get('.inventory-filter-time').element.previousElementSibling?.querySelector(
        '[aria-label="选择库存仓库"]',
      ),
    ).toBeTruthy()
    expect(view.find('.inventory-list.is-list').exists()).toBe(true)
    expect(view.get('.inventory-row').find('button[aria-label="复制 SKU SKU-1"]').exists()).toBe(true)
    await view.get('button[aria-label="卡片视图"]').trigger('click')
    expect(view.find('.inventory-list.is-grid').exists()).toBe(true)
    expect(view.get('.inventory-row').find('button[aria-label="复制 SKU SKU-1"]').exists()).toBe(true)
    expect(allStock).toHaveBeenCalledTimes(1)

    let finishRefresh!: (value: ReturnType<typeof result>) => void
    allStock.mockReturnValueOnce(
      new Promise((resolve) => {
        finishRefresh = resolve
      }),
    )
    const region = view.getComponent(AppDataRegion)
    const previousVersion = region.props('contentKey')
    await view.get('button[aria-label="刷新库存"]').trigger('click')
    expect(allStock).toHaveBeenLastCalledWith({ connection_id: 1, warehouse_code: '055' })
    expect(allStock).toHaveBeenCalledTimes(2)
    expect(region.props('loading')).toBe(false)
    expect(region.props('updating')).toBe(true)
    expect(region.props('contentKey')).toBe(previousVersion)
    expect(view.text()).toContain('商品 A')
    expect(stats.get('dl').text()).toBe('商品总数2可用1缺货1在途0')
    expect(useMessage().messages.value.find((item) => !item.leaving)).toMatchObject({
      type: 'info',
      text: '正在刷新库存',
    })
    const sample = result().data.results[0]!
    finishRefresh(
      result({ count: 1, results: [{ ...sample, product_name: '更新后', in_transit_quantity: '12' }] }),
    )
    await flushPromises()
    expect(region.props('updating')).toBe(false)
    expect(region.props('contentKey')).not.toBe(previousVersion)
    expect(view.text()).toContain('更新后')
    expect(stats.get('dl').text()).toBe('商品总数1可用0缺货1在途1')
    expect(useMessage().messages.value.find((item) => !item.leaving)).toMatchObject({
      type: 'success',
      text: '库存已刷新',
    })
    view.unmount()
  })

  it('缺货统计包含零和负数，忽略没有可用数量的行', async () => {
    const sample = result().data.results[0]!
    const rows = ['2', '0', '-1', null].map((available_quantity) => ({ ...sample, available_quantity }))
    allStock.mockResolvedValueOnce(result({ count: rows.length, results: rows }))
    const { view } = mountPage()
    await flushPromises()
    expect(view.get('[aria-label="整仓库存明细统计"] dl').text()).toContain('可用1缺货2')
    view.unmount()
  })

  it('七列卡片按整行分页，改窗口宽度后重新匹配列数，列表恢复原每页条数', async () => {
    const originalWidth = Object.getOwnPropertyDescriptor(window, 'innerWidth')!
    let width = 1920
    Object.defineProperty(window, 'innerWidth', { configurable: true, get: () => width })
    const sample = result().data.results[0]!
    const rows = Array.from({ length: 80 }, (_, index) => ({
      ...sample,
      external_sku: `SKU-${index + 1}`,
    }))
    allStock.mockResolvedValueOnce(result({ count: rows.length, results: rows }))
    const { view } = mountPage()

    try {
      await flushPromises()
      await view.get('button[aria-label="卡片视图"]').trigger('click')
      expect(view.findAll('.inventory-row')).toHaveLength(21)
      expect(view.get('.inventory-list').attributes('style')).toContain('--card-columns: 7')
      const sizeSelect = findSelect(view, '每页库存条数')
      expect(sizeSelect.props('options').map((option) => option.value)).toEqual(['14', '21', '42'])
      sizeSelect.vm.$emit('update:modelValue', '42')
      await flushPromises()
      expect(view.findAll('.inventory-row')).toHaveLength(42)
      await view.get('button[aria-label="下一页"]').trigger('click')
      expect(view.get('.inventory-row').text()).toContain('SKU-43')
      width = 1440
      window.dispatchEvent(new Event('resize'))
      await flushPromises()
      expect(view.get('.inventory-list').attributes('style')).toContain('--card-columns: 5')
      expect(view.findAll('.inventory-row')).toHaveLength(30)
      expect(view.get('.inventory-row').text()).toContain('SKU-1')
      width = 393
      window.dispatchEvent(new Event('resize'))
      await flushPromises()
      expect(view.get('.inventory-list').attributes('style')).toContain('--card-columns: 2')
      expect(view.findAll('.inventory-row')).toHaveLength(24)
      await view.get('button[aria-label="列表视图"]').trigger('click')
      expect(view.findAll('.inventory-row')).toHaveLength(20)
      expect(allStock).toHaveBeenCalledTimes(1)
    } finally {
      view.unmount()
      Object.defineProperty(window, 'innerWidth', originalWidth)
    }
  })

  it('手动刷新失败时用公共消息显示后端提示', async () => {
    const { view } = mountPage()
    await flushPromises()
    allStock.mockRejectedValueOnce(failure(504, 'yc_timeout', '元仓请求超时。'))
    await view.get('button[aria-label="刷新库存"]').trigger('click')
    await flushPromises()
    expect(useMessage().messages.value.find((item) => !item.leaving)).toMatchObject({
      type: 'error',
      text: '元仓请求超时。',
    })
    view.unmount()
  })

  it('055 仓展示图片和头程在途，缺图或加载失败时使用占位', async () => {
    const { view } = mountPage()
    await flushPromises()
    const [firstRow, secondRow] = view.findAll('.inventory-row')
    const image = firstRow!.get('img')
    expect(image.attributes()).toMatchObject({
      src: 'https://example.test/sku-1.png',
      loading: 'lazy',
    })
    expect(firstRow!.text()).toContain('头程在途0')
    expect(secondRow!.text()).toContain('头程在途—')
    expect(secondRow!.find('.inventory-thumbnail .bi-image').exists()).toBe(true)

    await image.trigger('error')
    expect(firstRow!.find('img').exists()).toBe(false)
    expect(firstRow!.find('.inventory-thumbnail .bi-image').exists()).toBe(true)

    allStock.mockResolvedValueOnce(result({ count: 2 }))
    await view.get('button[aria-label="刷新库存"]').trigger('click')
    await flushPromises()
    expect(view.find('.inventory-row img').exists()).toBe(true)
    view.unmount()
  })

  it.each([
    { synced_at: null, title: '尚未同步仓库', description: true },
    { synced_at: syncedAt, title: '该账号暂无可用仓库', description: false },
  ])('库存页只读仓库选项并展示 $title', async ({ synced_at, title, description }) => {
    warehouseList.mockResolvedValueOnce({
      code: 200,
      message: '',
      data: {
        connection_id: 1,
        warehouses: [],
        synced_at,
        default_site_code: null,
        default_warehouse_code: null,
      },
    })
    const { view } = mountPage()
    await flushPromises()
    expect(accounts).toHaveBeenCalledTimes(1)
    expect(warehouseList).toHaveBeenCalledExactlyOnceWith(1)
    expect(view.text()).toContain(title)
    expect(view.text().includes('请联系管理员同步仓库。')).toBe(description)
    expect(allStock).not.toHaveBeenCalled()
    expect(stock).not.toHaveBeenCalled()
    view.unmount()
  })

  it('手机端搜索独立，排序在筛选旁，刷新和视图切换保留在工具区', async () => {
    vi.stubGlobal('matchMedia', () => ({
      matches: true,
      addEventListener: vi.fn<MediaQueryList['addEventListener']>(),
      removeEventListener: vi.fn<MediaQueryList['removeEventListener']>(),
    }))
    const { view } = mountPage(true, true)

    try {
      await flushPromises()
      expect(view.find('header input[type="search"]').exists()).toBe(true)
      expect(view.find('button[aria-label="选择库存仓库"]').exists()).toBe(false)
      const filters = view.get('.mobile-filter-toggle')
      expect(filters.text()).toContain('库存筛选')
      expect(view.find('header button[aria-label="库存排序"]').exists()).toBe(false)
      expect(filters.element.nextElementSibling?.classList.contains('mobile-filter-actions')).toBe(true)
      expect(view.find('.mobile-filter-actions button[aria-label="库存排序"]').exists()).toBe(true)
      expect(view.find('.filter-tools button[aria-label="刷新库存"]').exists()).toBe(true)
      expect(view.find('.filter-tools [aria-label="库存显示方式"]').exists()).toBe(true)
      await filters.trigger('click')
      await view.get('button[aria-label="选择库存仓库"]').trigger('click')
      const warehouse = view.findAll('[role="option"]').find((option) =>
        option.text().includes('元仓马来西亚'),
      )
      expect(warehouse).toBeDefined()
      await warehouse!.trigger('click')
      await flushPromises()
      expect(allStock).toHaveBeenLastCalledWith({ connection_id: 1, warehouse_code: '008' })
      expect(view.get('.inventory-readout').text()).toContain('元仓马来西亚')
    } finally {
      view.unmount()
      vi.unstubAllGlobals()
    }
  })

  it('自动加载 055 后在 230 条数据上搜索和翻页，手动刷新才再取整仓', async () => {
    expect(pageComponentRegistry['inventory-query']?.permissionCode).toBe('inventory.view')
    expect(await pageComponentRegistry['inventory-query']?.component()).toHaveProperty(
      'default',
      (await import('@/views/inventory/InventoryWorkspace.vue')).default,
    )
    const sample = result().data.results[0]!
    const rows = Array.from({ length: 230 }, (_, index) => ({
      ...sample,
      external_sku: `SKU-${index + 1}`,
      product_name: index === 224 ? '第三批咖啡杯' : `库存商品 ${index + 1}`,
    }))
    allStock
      .mockResolvedValueOnce(result({ count: 230, results: rows }))
      .mockResolvedValueOnce(
        result({ count: 230, results: rows, fetched_at: '2026-12-01T11:00:00+08:00' }),
      )
    const { view } = mountPage()
    expect(view.text()).toContain('正在读取库存数据')
    await flushPromises()
    expect(warehouseList).toHaveBeenCalledExactlyOnceWith(1)
    expect(allStock).toHaveBeenCalledExactlyOnceWith({
      connection_id: 1,
      warehouse_code: '055',
    })
    expect(view.findAll('.inventory-row')).toHaveLength(20)
    expect(view.get('.inventory-row').text()).toContain('10.5可用库存0头程在途0待上架—')
    expect(view.text()).toContain('共 230 条库存明细')
    expect(view.get('time').attributes('datetime')).toBe('2026-12-01T10:00:00+08:00')
    await view.get('button[aria-label="下一页"]').trigger('click')
    expect(view.text()).toContain('2 / 12')
    const search = view.get('input[type="search"]')
    await search.setValue(' sku-225 ')
    expect(view.findAll('.inventory-row')).toHaveLength(1)
    expect(view.text()).toContain('第三批咖啡杯')
    expect(view.text()).toContain('1 / 1')
    await search.setValue('咖啡杯')
    expect(view.findAll('.inventory-row')).toHaveLength(1)
    await search.setValue('')
    findSelect(view, '每页库存条数').vm.$emit('update:modelValue', '5')
    await flushPromises()
    expect(view.findAll('.inventory-row')).toHaveLength(5)
    expect(allStock).toHaveBeenCalledTimes(1)
    expect(stock).not.toHaveBeenCalled()
    await view.get('button[aria-label="刷新库存"]').trigger('click')
    await flushPromises()
    expect(allStock).toHaveBeenCalledTimes(2)
    expect(view.get('time').attributes('datetime')).toBe('2026-12-01T11:00:00+08:00')
    view.unmount()
  })

  it('整仓排序先搜索再翻页，保留库存小数精度并把空值放最后', async () => {
    const sample = result().data.results[0]!
    const quantities: Record<number, string> = {
      1: '0',
      2: '2',
      10: '10',
      24: '10000000000000000.100',
      25: '10000000000000000.200',
    }
    const rows = Array.from({ length: 25 }, (_, index) => ({
      ...sample,
      external_sku: `SKU-${index + 1}`,
      product_name: index === 24 ? 'Z 其它商品' : `A 筛中商品 ${index + 1}`,
      total_quantity: quantities[index + 1] ?? null,
    })).reverse()
    allStock.mockResolvedValueOnce(result({ count: rows.length, results: rows }))
    const { view } = mountPage()
    await flushPromises()
    const sort = findSelect(view, '库存排序')
    expect(
      sort.element.nextElementSibling?.querySelector('button[aria-label="每页库存条数"]'),
    ).toBeTruthy()
    expect(sort.props('options').map((option) => option.label)).toEqual([
      '默认排序',
      '商品名称 A-Z',
      '总库存 高-低',
      '总库存 低-高',
    ])
    expect(view.get('.inventory-row').text()).toContain('SKU-25')
    await view.get('button[aria-label="下一页"]').trigger('click')
    expect(view.text()).toContain('2 / 2')
    sort.vm.$emit('update:modelValue', 'name')
    await flushPromises()
    expect(view.text()).toContain('1 / 2')
    expect(view.findAll('.app-copy-text-value').slice(0, 2).map((sku) => sku.text())).toEqual([
      'SKU-1',
      'SKU-2',
    ])

    sort.vm.$emit('update:modelValue', 'total-high')
    await flushPromises()
    expect(view.findAll('.app-copy-text-value').slice(0, 2).map((sku) => sku.text())).toEqual([
      'SKU-25',
      'SKU-24',
    ])
    await view.get('input[type="search"]').setValue('筛中')
    expect(view.get('.inventory-row').text()).toContain('SKU-24')
    sort.vm.$emit('update:modelValue', 'total-low')
    await flushPromises()
    expect(view.findAll('.app-copy-text-value').slice(0, 5).map((sku) => sku.text())).toEqual([
      'SKU-1',
      'SKU-2',
      'SKU-10',
      'SKU-24',
      'SKU-23',
    ])
    expect(allStock).toHaveBeenCalledTimes(1)
    expect(stock).not.toHaveBeenCalled()
    view.unmount()
  })

  it('整仓超限才回退到服务端分页，禁止搜索并保留分页越界处理', async () => {
    allStock.mockRejectedValueOnce(failure(422, 'stock_full_limit_exceeded', '超过整仓上限。'))
    stock
      .mockResolvedValueOnce(result())
      .mockRejectedValueOnce(failure(404, 'stock_page_out_of_range', '已超出库存页码。'))
      .mockResolvedValueOnce(result({ count: 2, total_pages: 1 }))
    const { view } = mountPage()
    await flushPromises()
    expect(view.text()).toContain('整仓搜索已停用')
    expect(findSelect(view, '库存排序').props('disabled')).toBe(true)
    expect(view.get('[aria-label="整仓库存明细统计"] dl').text()).toBe(
      '商品总数21可用—缺货—在途—',
    )
    expect(view.get('input[type="search"]').attributes('disabled')).toBeDefined()
    expect(view.get('.inventory-row img').attributes('src')).toBe('https://example.test/sku-1.png')
    expect(view.get('.inventory-row').text()).toContain('头程在途0')
    await view.get('button[aria-label="下一页"]').trigger('click')
    await flushPromises()
    expect(stock.mock.calls.map(([params]) => params.page)).toEqual([1, 2, 1])
    expect(view.text()).toContain('1 / 1')
    findSelect(view, '每页库存条数').vm.$emit('update:modelValue', '5')
    await flushPromises()
    expect(stock).toHaveBeenLastCalledWith({
      connection_id: 1,
      warehouse_code: '055',
      page: 1,
      page_size: 5,
    })
    await view.get('button[aria-label="卡片视图"]').trigger('click')
    await flushPromises()
    expect(stock).toHaveBeenLastCalledWith({
      connection_id: 1,
      warehouse_code: '055',
      page: 1,
      page_size: 9,
    })
    expect(allStock).toHaveBeenCalledTimes(1)
    view.unmount()
  })

  it('无有效默认仓时提示选仓，切仓与切账号均忽略旧库存响应', async () => {
    warehouseList.mockResolvedValueOnce({
      code: 200,
      message: '',
      data: {
        connection_id: 1,
        warehouses: [first, second],
        synced_at: syncedAt,
        default_site_code: 'TH',
        default_warehouse_code: '999',
      },
    })
    let receiveOldStock!: (data: ReturnType<typeof result>) => void
    allStock
      .mockReturnValueOnce(
        new Promise((resolve) => {
          receiveOldStock = resolve
        }),
      )
      .mockResolvedValueOnce(result({ warehouse: second, results: [] }))
    const { view } = mountPage()
    await flushPromises()
    expect(view.text()).toContain('请选择仓库查看实时库存')
    expect(allStock).not.toHaveBeenCalled()
    const accountSelect = findSelect(view, '库存账号')
    const warehouseSelect = findSelect(view, '选择库存仓库')
    expect(warehouseSelect!.props('options')).toContainEqual({
      value: '055',
      label: 'YCTH-FULIN · 泰国',
    })
    warehouseSelect!.vm.$emit('update:modelValue', '055')
    warehouseSelect!.vm.$emit('update:modelValue', '008')
    await flushPromises()
    receiveOldStock(result())
    await flushPromises()
    expect(view.text()).toContain('该仓暂无库存明细')
    expect(view.text()).not.toContain('商品 A')
    expect(allStock).toHaveBeenLastCalledWith({
      connection_id: 1,
      warehouse_code: '008',
    })
    warehouseList.mockResolvedValueOnce({
      code: 200,
      message: '',
      data: {
        connection_id: 2,
        warehouses: [second],
        synced_at: syncedAt,
        default_site_code: 'MY',
        default_warehouse_code: '008',
      },
    })
    accountSelect!.vm.$emit('update:modelValue', '2')
    await flushPromises()
    expect(allStock).toHaveBeenLastCalledWith({
      connection_id: 2,
      warehouse_code: '008',
    })
    view.unmount()
  })

  it('普通失败可重试，403 清掉库存和查询入口', async () => {
    allStock
      .mockRejectedValueOnce(failure(504, 'yc_timeout', '元仓请求超时。'))
      .mockRejectedValueOnce(failure(403, 'forbidden', '没有库存权限。'))
    const { view } = mountPage()
    await flushPromises()
    expect(view.text()).toContain('元仓请求超时。')
    await view.get('.app-data-state button').trigger('click')
    await flushPromises()
    expect(allStock).toHaveBeenCalledTimes(2)
    expect(stock).not.toHaveBeenCalled()
    expect(view.text()).toContain('没有库存权限。')
    expect(view.findAllComponents(AppSelect)).toHaveLength(0)
    expect(view.find('.app-data-state button').exists()).toBe(false)
    view.unmount()
  })

  it('整仓总数变化时提示刷新，不回退到原分页', async () => {
    allStock.mockRejectedValueOnce(failure(409, 'stock_total_changed', '库存总数变化。'))
    const { view } = mountPage()
    await flushPromises()
    expect(view.text()).toContain('读取期间库存明细总数发生变化，请刷新库存。')
    expect(stock).not.toHaveBeenCalled()
    await view.get('.app-data-state button').trigger('click')
    await flushPromises()
    expect(allStock).toHaveBeenCalledTimes(2)
    expect(view.findAll('.inventory-row')).toHaveLength(2)
    view.unmount()
  })

  it('没有库存权限时不请求任何数据', async () => {
    const { view } = mountPage(false)
    await flushPromises()
    expect(view.text()).toContain('当前账号没有库存查看权限。')
    expect(accounts).not.toHaveBeenCalled()
    expect(warehouseList).not.toHaveBeenCalled()
    expect(stock).not.toHaveBeenCalled()
    expect(allStock).not.toHaveBeenCalled()
    view.unmount()
  })
})
