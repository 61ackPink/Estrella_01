import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'

import AppSelect from '@/components/forms/AppSelect.vue'
import { useMessage } from '@/composables/useMessage'
import { usePermissionStore } from '@/stores/permission'
import InventoryBundleView from '@/views/inventory/InventoryBundleView.vue'
import InventoryWarehouseFilters from '@/views/inventory/InventoryWarehouseFilters.vue'

const request = vi.hoisted(() => ({ get: vi.fn(), post: vi.fn() }))
vi.mock('@/api/request', () => ({ default: request }))
vi.mock('@/config/app', () => ({ appConfig: { apiBaseUrl: 'http://localhost' } }))

const rights = ['inventory.bundles.view', 'integrations.connection.view', 'warehouse.catalog.view']
const warehouse = { id: 12, warehouse_code: '055', name: '默认仓', site_code: 'TH', is_enabled: true }
const rows = Array.from({ length: 23 }, (_, i) => ({
  id: i, bundle_sku: `SET-${i}`, bundle_name: `组合${i}`, available_sets: 22 - i,
  img_url: i ? null : '/bad.png',
  items: i === 0 ? Array.from({ length: 10 }, (_, j) => ({
    product_name: `杯子${j}`, product_sku: `CUP-${j}`, erp_sku: null,
    img_url: '/cup.png', required_quantity: j + 1, available_quantity: 22,
  })) : i === 1 ? [] : [{ product_name: `配件${i}`, product_sku: `PART-${i}`, erp_sku: 'ERP-A',
    img_url: null, required_quantity: 2, available_quantity: 2 * (22 - i) }],
}))
const stock = { connection_id: 7, warehouse, count: rows.length, results: rows, fetched_at: '2026-12-12T12:00:00+08:00' }

/** 模拟新版接口的统一返回格式。 */
function response(data: unknown) {
  return { data: { code: 200, data } }
}

beforeEach(() => {
  vi.stubGlobal('localStorage', { getItem: () => null, setItem: vi.fn() })
  vi.stubGlobal('matchMedia', () => ({ matches: false, addEventListener: vi.fn(), removeEventListener: vi.fn() }))
  request.post.mockReset()
  request.get.mockReset().mockImplementation(async (url: string) => {
    if (url === '/integrations/connections/') return response({ total_pages: 1, results: [{ id: 7, name: '元仓', is_active: true }] })
    if (url === '/warehouse/connections/7/warehouses/') return response({ total_pages: 1,
      results: [warehouse, { ...warehouse, id: 13, warehouse_code: '008', name: '第二仓' }] })
    if (url === '/warehouse/connections/7/defaults/') return response({ default_warehouse: warehouse })
    if (url === '/inventory/bundles/') return response(stock)
    throw new Error(url)
  })
})
afterEach(() => {
  vi.unstubAllGlobals()
})

/** 用指定的普通角色权限打开页面。 */
async function openPage(codes = rights) {
  const pinia = createPinia()
  usePermissionStore(pinia).permissionCodes = [...codes]
  const view = mount(InventoryBundleView, { global: { plugins: [pinia], stubs: { teleport: true } } })
  await flushPromises()
  return view
}

it('默认仓只读一次，翻页、搜索子商品、排序、筛选和打开详情都在本地完成', async () => {
  const view = await openPage()
  expect(request.get).toHaveBeenLastCalledWith('/inventory/bundles/', { params: { connection_id: 7, warehouse_id: 12 } })
  expect(view.find('.bundle-sync').exists()).toBe(false)
  expect(view.find('[aria-label="选择同步方式"]').exists()).toBe(false)
  expect(view.findAll('.bundle-row')).toHaveLength(20)
  expect(view.get('.bundle-row').classes()).toContain('app-data-list')
  expect(view.get('.bundle-row').findAll('.bundle-preview img')).toHaveLength(8)
  expect(view.get('.bundle-more').text()).toBe('+2')
  expect(view.get('.bundle-preview').text()).toContain('×2')
  await view.get('.bundle-row img').trigger('error')
  expect(view.get('.bundle-row').find('.bi-image').exists()).toBe(true)
  await view.get('button[aria-label="下一页"]').trigger('click')
  expect(view.findAll('.bundle-row')).toHaveLength(3)
  const input = view.get('input[aria-label="搜索组合或子商品"]')
  for (const term of ['part-22', '配件22', 'set-22', '组合22']) {
    await input.setValue(term)
    expect(view.findAll('.bundle-row')).toHaveLength(1)
    expect(view.get('.bundle-row').text()).toContain('可组 0 套')
  }
  await view.get('.bundle-row').trigger('click')
  expect(view.get('.bundle-items').text()).toContain('ERP-A')
  expect(view.get('.bundle-items').text()).toContain('可用库存0')
  await view.get('[aria-label="关闭弹出层"]').trigger('click')
  expect(view.find('.bundle-items').exists()).toBe(false)
  await input.setValue('')
  view.findAllComponents(AppSelect).find((s) => s.props('ariaLabel') === '库存排序')!.vm.$emit('update:modelValue', 'low')
  await flushPromises()
  expect(view.get('.bundle-row').text()).toContain('SET-22')
  view.findAllComponents(AppSelect).find((s) => s.props('ariaLabel') === '库存状态')!.vm.$emit('update:modelValue', 'empty')
  await flushPromises()
  expect(view.findAll('.bundle-row')).toHaveLength(1)
  expect(request.get).toHaveBeenCalledTimes(4)
  await view.get('[aria-label="刷新组合库存"]').trigger('click')
  await flushPromises()
  expect(request.get).toHaveBeenCalledTimes(5)
  view.unmount()
})

it('手机卡片预览前三种，弹窗显示全部子商品，复制不会打开弹窗', async () => {
  vi.stubGlobal('innerWidth', 390)
  vi.stubGlobal('matchMedia', () => ({ matches: true, addEventListener: vi.fn(), removeEventListener: vi.fn() }))
  const view = await openPage()
  expect(view.get('.bundle-row').findAll('.bundle-preview img')).toHaveLength(3)
  expect(view.get('.bundle-more').text()).toBe('+7')
  expect(view.find('.bundle-part').exists()).toBe(false)
  await view.get('[aria-label="卡片视图"]').trigger('click')
  expect(view.findAll('.bundle-row')).toHaveLength(12)
  expect(view.get('.bundle-row').classes()).toContain('app-data-grid')
  await view.get('.app-copy-text').trigger('click')
  expect(view.find('.bundle-items').exists()).toBe(false)
  expect(view.get('.bundle-more').text()).toBe('+7')
  await view.get('.bundle-row').trigger('click')
  expect(view.get('[role="dialog"][aria-label="组合详情"]').text()).toContain('SET-0')
  expect(view.findAll('.bundle-item')).toHaveLength(10)
  expect(view.get('.inventory-list').element.children).toHaveLength(12)
  await view.get('[aria-label="关闭弹出层"]').trigger('click')
  await view.findAll('.bundle-row')[1]!.get('.bundle-label button').trigger('click')
  expect(view.get('.bundle-items').text()).toContain('暂无子商品')
  expect(request.get).toHaveBeenCalledTimes(4)
  view.unmount()
})

it('同步不带请求体，防止重复提交，成功重读并显示统计，失败保留数据', async () => {
  const view = await openPage([...rights, 'inventory.bundles.sync'])
  let finish!: (value: unknown) => void
  request.post.mockReturnValueOnce(new Promise((resolve) => { finish = resolve }))
  const button = view.get('.bundle-sync')
  await button.trigger('click')
  await button.trigger('click')
  expect(request.post).toHaveBeenCalledTimes(1)
  expect(request.post).toHaveBeenCalledWith('/inventory/connections/7/bundles/sync/', undefined,
    { params: { sync_mode: 'incremental' }, timeout: 120000 })
  expect(button.text()).toBe('同步中')
  expect(view.get('button[aria-label="选择同步方式"]').attributes('disabled')).toBeDefined()
  finish(response({ count: 33, created_count: 3, updated_count: 2, unchanged_count: 28 }))
  await flushPromises()
  expect(useMessage().messages.value[0]?.text).toBe('采集 33 条，新增 3 条，更新 2 条，未变化 28 条')
  expect(request.get).toHaveBeenCalledTimes(5)
  request.post.mockRejectedValueOnce({ isAxiosError: true, response: { status: 409, data: { message: '组合总数变化' } } })
  await button.trigger('click')
  await flushPromises()
  expect(useMessage().messages.value[0]?.text).toBe('组合总数变化')
  expect(button.attributes('disabled')).toBeUndefined()
  expect(view.findAll('.bundle-row')).toHaveLength(20)
  view.unmount()
})

it('下拉增量直接执行，全量取消不提交，确认后空请求体同步并刷新', async () => {
  const view = await openPage([...rights, 'inventory.bundles.sync'])
  const trigger = view.get('button[aria-label="选择同步方式"]')
  const result = response({ count: 33, created_count: 0, updated_count: 0, unchanged_count: 33 })
  request.post.mockResolvedValue(result)
  await trigger.trigger('click')
  const options = view.findAll('[role="option"]')
  expect(options.map(option => option.text())).toEqual(['增量同步', '全量同步'])
  await options[0]!.trigger('click')
  await flushPromises()
  expect(request.post).toHaveBeenCalledWith('/inventory/connections/7/bundles/sync/', undefined,
    { params: { sync_mode: 'incremental' }, timeout: 120000 })

  await trigger.trigger('click')
  await view.findAll('[role="option"]')[1]!.trigger('click')
  expect(view.get('[role="dialog"]').text()).toContain('全部历史组合，耗时可能较长')
  await view.findAll('button').find(button => button.text() === '取消')!.trigger('click')
  expect(request.post).toHaveBeenCalledTimes(1)

  await trigger.trigger('click')
  await view.findAll('[role="option"]')[1]!.trigger('click')
  expect(request.post).toHaveBeenCalledTimes(1)
  await view.findAll('button').find(button => button.text() === '确认全量同步')!.trigger('click')
  await flushPromises()
  expect(request.post).toHaveBeenCalledTimes(2)
  expect(request.post).toHaveBeenLastCalledWith('/inventory/connections/7/bundles/sync/', undefined,
    { params: { sync_mode: 'full' }, timeout: 120000 })
  expect(request.get).toHaveBeenCalledTimes(6)
  expect(trigger.attributes('disabled')).toBeUndefined()
  view.unmount()
})

it('切仓后忽略迟到的刷新结果', async () => {
  const view = await openPage()
  let finish!: (value: unknown) => void
  request.get.mockReturnValueOnce(new Promise((resolve) => { finish = resolve }))
    .mockResolvedValueOnce(response({ ...stock, results: [], count: 0 }))
  await view.get('[aria-label="刷新组合库存"]').trigger('click')
  view.getComponent(InventoryWarehouseFilters).vm.$emit('change-warehouse', '008')
  await flushPromises()
  expect(request.get).toHaveBeenLastCalledWith('/inventory/bundles/', { params: { connection_id: 7, warehouse_id: 13 } })
  finish(response(stock))
  await flushPromises()
  expect(view.text()).toContain('该仓暂无组合')
  expect(view.find('.bundle-row').exists()).toBe(false)
  view.unmount()
})

it('多账号先手选，换账号后旧账号同步完成不会刷新新账号或恢复原来的仓库', async () => {
  request.get.mockResolvedValueOnce(response({ total_pages: 1, results: [
    { id: 7, name: '元仓', is_active: true }, { id: 9, name: '另一账号', is_active: true },
  ] }))
  const view = await openPage([...rights, 'inventory.bundles.sync'])
  const filters = view.getComponent(InventoryWarehouseFilters)
  expect(request.get).toHaveBeenCalledTimes(1)
  filters.vm.$emit('change-connection', '7')
  await flushPromises()
  await view.get('.bundle-row').trigger('click')
  let finish!: (value: unknown) => void
  request.post.mockReturnValueOnce(new Promise((resolve) => { finish = resolve }))
  await view.get('.bundle-sync').trigger('click')
  request.get.mockResolvedValueOnce(response({ total_pages: 1, results: [{ ...warehouse, id: 18 }] }))
    .mockResolvedValueOnce(response({ default_warehouse: null }))
  filters.vm.$emit('change-connection', '9')
  await flushPromises()
  expect(view.find('.bundle-items').exists()).toBe(false)
  expect(view.text()).toContain('请选择仓库')
  filters.vm.$emit('change-warehouse', '055')
  await flushPromises()
  expect(request.get).toHaveBeenLastCalledWith('/inventory/bundles/', { params: { connection_id: 9, warehouse_id: 18 } })
  finish(response({ count: 0, created_count: 0, updated_count: 0, unchanged_count: 0 }))
  await flushPromises()
  expect(request.get).toHaveBeenCalledTimes(7)
  view.unmount()
})

it('读取失败显示后端提示，重试仅重新请求组合库存', async () => {
  const view = await openPage()
  request.get.mockRejectedValueOnce({ isAxiosError: true, response: { status: 502, data: { message: '服务商查询失败' } } })
  await view.get('[aria-label="刷新组合库存"]').trigger('click')
  await flushPromises()
  expect(view.text()).toContain('服务商查询失败')
  await view.findAll('button').find((button) => button.text() === '重新加载')!.trigger('click')
  await flushPromises()
  expect(view.findAll('.bundle-row')).toHaveLength(20)
  expect(request.get).toHaveBeenCalledTimes(6)
  view.unmount()
})

it('缺少组合或选仓权限时不请求接口', async () => {
  for (const codes of [['inventory.bundles.view'], ['inventory.stock.view', ...rights.slice(1)]]) {
    const view = await openPage(codes)
    expect(view.text()).toContain('请联系管理员')
    expect(request.get).not.toHaveBeenCalled()
    view.unmount()
  }
})
