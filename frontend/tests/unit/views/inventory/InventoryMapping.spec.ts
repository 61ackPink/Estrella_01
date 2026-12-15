import { flushPromises, mount } from '@vue/test-utils'
import { nextTick } from 'vue'
import { createPinia } from 'pinia'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import AppSelect from '@/components/forms/AppSelect.vue'
import { usePermissionStore } from '@/stores/permission'
import InventoryWorkspace from '@/views/inventory/InventoryWorkspace.vue'
import InventoryWarehouseFilters from '@/views/inventory/InventoryWarehouseFilters.vue'

const request = vi.hoisted(() => ({ get: vi.fn(), post: vi.fn(), patch: vi.fn(), delete: vi.fn() }))
vi.mock('@/api/request', () => ({ default: request }))
vi.mock('@/config/app', () => ({ appConfig: { apiBaseUrl: 'http://localhost' } }))

const warehouse = { id: 12, warehouse_code: '055', name: '测试仓', site_code: 'TH', is_enabled: true }
const scope = { connection_id: 7, warehouse_id: 12 }
const mapping = { id: 92, connection_id: 7, site_code: 'TH', product_sku: '001A',
  product_id: 15, internal_sku: 'P015', product_name: '内部杯子' }
const optionsUrl = '/inventory/product-mappings/options/'

/** 模拟接口响应，只传页面需要的普通字段。 */
function response(data: unknown) {
  return { data: { code: 200, data } }
}

beforeEach(() => {
  vi.resetAllMocks()
  vi.stubGlobal('localStorage', { getItem: () => null, setItem: vi.fn() })
  vi.stubGlobal('matchMedia', () => ({ matches: false, addEventListener: vi.fn(), removeEventListener: vi.fn() }))
  request.get.mockImplementation(async (url, config) => {
    if (url === '/integrations/connections/') return response({ total_pages: 1, results: [{ id: 7, name: '元仓', is_active: true }] })
    if (url.endsWith('/warehouses/')) return response({ total_pages: 1, results: [warehouse,
      { ...warehouse, id: 13, warehouse_code: '008', site_code: 'MY' }] })
    if (url.endsWith('/defaults/')) return response({ default_warehouse: warehouse })
    if (url === optionsUrl) return response({ page: config.params.page, total_pages: 2, page_size: 20, count: 22, results: [
      { id: 8, sku: 'P008', name_zh: '其他商品', is_mapped: true },
      { id: 15, sku: 'P015', name_zh: '内部杯子', is_mapped: false },
    ] })
    if (url !== '/inventory/stock/') throw new Error(url)
    const row = { image_url: null, product_sku: '001A', product_name: '海外仓杯子', available_quantity: 5, is_mapped: false,
      internal_name: null, internal_sku: null, mapping_id: null, product_id: null }
    const currentWarehouse = config.params.warehouse_id === 12 ? warehouse
      : { ...warehouse, id: 13, warehouse_code: '008', site_code: 'MY' }
    return response({ connection_id: 7, warehouse: currentWarehouse, count: 3, fetched_at: '2026-12-15T12:00:00Z',
      results: [row, { ...row, product_sku: ' 001A ', available_quantity: 0 }, { ...row, product_sku: '002B', is_mapped: true,
        mapping_id: 93, product_id: 8, internal_name: '内部商品', internal_sku: 'P008' }] })
  })
})
afterEach(() => { vi.unstubAllGlobals() })

/** 用普通角色打开库存，按需授予管理权限，不授予商品主档查看权限。 */
async function openStock(manage = false, transition = true) {
  const pinia = createPinia()
  usePermissionStore(pinia).permissionCodes = ['inventory.stock.view', 'integrations.connection.view',
    'warehouse.catalog.view', ...(manage ? ['inventory.product_mapping.manage'] : [])]
  const view = mount(InventoryWorkspace, { global: { plugins: [pinia], stubs: { teleport: transition, transition } } })
  await flushPromises()
  /** 同名按钮优先点击最上层弹窗的操作。 */
  async function click(text: string) {
    await view.findAll('button').filter(button => button.text() === text).at(-1)!.trigger('click')
    await flushPromises()
  }
  /** 从商品名旁边直接打开关联，不经过商品详情。 */
  async function openMapping() {
    await view.get('.mapping-trigger').trigger('click')
    await flushPromises()
    expect(view.find('[aria-label="商品详情"]').exists()).toBe(false)
  }
  return { view, click, openMapping }
}

it('只读用户能按内部 SKU、名称和状态筛选，详情没有管理入口', async () => {
  vi.stubGlobal('localStorage', { getItem: () => 'grid', setItem: vi.fn() })
  const { view } = await openStock()
  expect(view.find('.mapping-trigger').exists()).toBe(false)
  const search = view.get('input[aria-label="搜索库存 SKU 或商品名"]')
  for (const keyword of ['p008', '内部商品']) {
    await search.setValue(keyword)
    expect(view.findAll('.inventory-row')).toHaveLength(1)
    expect(view.get('.app-data-grid').text()).toContain('已关联')
  }
  const filter = view.findAllComponents(AppSelect).find(item => item.props('ariaLabel') === '关联状态')!
  filter.vm.$emit('update:modelValue', 'unmapped')
  await flushPromises()
  expect(view.find('.inventory-row').exists()).toBe(false)
  await search.setValue('')
  expect(view.findAll('.inventory-row')).toHaveLength(2)
  filter.vm.$emit('update:modelValue', 'mapped')
  await flushPromises()
  await view.get('.inventory-row').trigger('click')
  expect(view.get('[role="dialog"]').text()).toContain('内部商品')
  expect(view.text()).not.toMatch(/建立关联|修改关联|解除关联/)
  expect(request.get).toHaveBeenCalledTimes(4)
  view.unmount()
})

it('关联弹窗打开和取消时都走公共过渡', async () => {
  const { view } = await openStock(true, false)
  await vi.waitFor(() => expect(view.find('.mapping-trigger').exists()).toBe(true))
  // 在下一帧之前检查过渡类，避免测试环境没有 CSS 时动画直接结束。
  await view.get('.mapping-trigger').trigger('click')
  expect(document.querySelector('.modal-fade-enter-active .mapping-picker')).toBeTruthy()
  document.querySelector<HTMLButtonElement>('.modal-footer button')!.click()
  await nextTick()
  expect(document.querySelector('.modal-fade-leave-active .mapping-picker')).toBeTruthy()
  view.unmount()
})

it('卡片的关联入口与详情分开，点击候选整行即可选择', async () => {
  vi.stubGlobal('localStorage', { getItem: () => 'grid', setItem: vi.fn() })
  const { view, openMapping, click } = await openStock(true)
  expect(view.findAll('.app-data-grid .stock-title .mapping-trigger')).toHaveLength(3)
  await openMapping()
  await view.findAll('.mapping-option')[1]!.trigger('click')
  expect(view.get('input[value="15"]').element).toHaveProperty('checked', true)
  await click('取消')
  await view.get('.inventory-row').trigger('click')
  expect(view.get('[role="dialog"]').attributes('aria-label')).toBe('商品详情')
  view.unmount()
})

it('分页和远程搜索后建立、修改、取消解除与确认解除，更新同 SKU 的所有行且不重读库存', async () => {
  const { view, click, openMapping } = await openStock(true)
  await openMapping()
  expect(view.find('input[value="8"]').exists()).toBe(false)
  expect(view.get('.mapping-option').text()).toContain('已关联')
  await view.get('.mapping-picker [aria-label="下一页"]').trigger('click')
  expect(request.get).toHaveBeenLastCalledWith(optionsUrl, { params: { ...scope, keyword: '', page: 2, page_size: 20 } })
  await view.get('input[aria-label="搜索内部商品"]').setValue('P015')
  await view.get('.mapping-picker form').trigger('submit')
  await flushPromises()
  expect(request.get).toHaveBeenLastCalledWith(optionsUrl, { params: { ...scope, keyword: 'P015', page: 1, page_size: 20 } })
  request.post.mockResolvedValueOnce(response(mapping))
  await view.get('input[value="15"]').setValue()
  await click('保存关联')
  expect(request.post).toHaveBeenCalledWith('/inventory/product-mappings/', { ...scope, product_sku: '001A', product_id: 15 })
  expect(view.findAll('.stock-mapping').map(n => n.text())).toEqual(['已关联P015', '已关联P015', '已关联P008'])
  expect(view.find('.mapping-trigger .is-mapped').exists()).toBe(true)
  request.get.mockResolvedValueOnce(response({ page: 1, total_pages: 1, results: [
    { id: 16, sku: 'P016', name_zh: '替换商品', is_mapped: false },
  ] }))
  await openMapping()
  expect(view.get('[role="dialog"]').text()).toContain('海外仓杯子')
  expect(view.get('[role="dialog"]').text()).toContain('内部杯子')
  await view.get('input[value="16"]').setValue()
  request.patch.mockRejectedValueOnce(new Error('关联冲突'))
  await click('保存关联')
  expect(view.get('.stock-mapping').text()).toContain('P015')
  request.patch.mockResolvedValueOnce(response({ ...mapping, product_id: 16, internal_sku: 'P016', product_name: '替换商品' }))
  await click('保存关联')
  expect(request.patch).toHaveBeenLastCalledWith('/inventory/product-mappings/92/', { ...scope, product_id: 16 })
  expect(view.get('.stock-mapping').text()).toContain('P016')
  await openMapping()
  await click('解除关联')
  await click('取消')
  expect(request.delete).not.toHaveBeenCalled()
  await click('解除关联')
  await click('解除关联')
  expect(request.delete).toHaveBeenCalledWith('/inventory/connections/7/product-mappings/92/')
  expect(view.findAll('.stock-mapping').map(n => n.text())).toEqual(['未关联', '未关联', '已关联P008'])
  expect(request.get.mock.calls.filter(([url]) => url === '/inventory/stock/')).toHaveLength(1)
  view.unmount()
})

it('搜索词变化后忽略旧结果，过长的关键词不提交', async () => {
  const { view, click, openMapping } = await openStock(true)
  let finish!: (result: unknown) => void
  request.get.mockReturnValueOnce(new Promise(resolve => { finish = resolve }))
  await openMapping()
  const search = view.get('input[aria-label="搜索内部商品"]')
  await search.setValue('杯子')
  await view.get('.mapping-picker form').trigger('submit')
  await flushPromises()
  finish(response({ page: 1, total_pages: 1, results: [] }))
  await flushPromises()
  expect(view.get('.mapping-results').text()).toContain('内部杯子')
  await search.setValue('A'.repeat(101))
  await view.get('.mapping-picker form').trigger('submit')
  expect(view.text()).toContain('最多 100 个字符')
  expect(request.get.mock.calls.filter(([url]) => url === optionsUrl)).toHaveLength(2)
  view.unmount()
})

it('切仓时关闭关联弹窗，迟到的保存结果不能改新仓的同名 SKU', async () => {
  const { view, click, openMapping } = await openStock(true)
  await openMapping()
  await view.get('input[value="15"]').setValue()
  let finish!: (result: unknown) => void
  request.post.mockReturnValueOnce(new Promise(resolve => { finish = resolve }))
  await click('保存关联')
  view.getComponent(InventoryWarehouseFilters).vm.$emit('change-warehouse', '008')
  await flushPromises()
  finish(response(mapping))
  await flushPromises()
  expect(view.find('[role="dialog"]').exists()).toBe(false)
  expect(view.get('.stock-mapping').text()).toBe('未关联')
  view.unmount()
})
