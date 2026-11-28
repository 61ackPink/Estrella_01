// @vitest-environment jsdom

import { flushPromises, shallowMount } from '@vue/test-utils'
import { describe, expect, it, vi } from 'vitest'
import type { Router } from 'vue-router'

import AppDataState from '@/components/data-display/AppDataState.vue'
import AppSelect from '@/components/forms/AppSelect.vue'
import type * as InventoryApi from '@/modules/inventory/api'
import type { InventoryStockListData } from '@/modules/inventory/types'
import type * as ProductApi from '@/modules/products/api'
import InventoryMappingDialog from '@/views/inventory/components/InventoryMappingDialog.vue'

const { getStock, createMapping, push } = vi.hoisted(() => ({
  getStock:
    vi.fn<
      (
        ...params: Parameters<typeof InventoryApi.getInventoryStock>
      ) => Promise<{ data: Pick<InventoryStockListData, 'stock_status' | 'results'> }>
    >(),
  createMapping: vi.fn<typeof InventoryApi.createInventoryProductMapping>(),
  push: vi.fn<Router['push']>(),
}))

vi.mock('@/modules/inventory/api', () => ({
  getInventoryStock: getStock,
  createInventoryProductMapping: createMapping,
  updateInventoryProductMapping: vi.fn<typeof InventoryApi.updateInventoryProductMapping>(),
}))
vi.mock('@/modules/products/api', () => ({
  getProductList: vi.fn<typeof ProductApi.getProductList>(),
}))
vi.mock('@/stores/permission', () => ({
  usePermissionStore: () => ({ hasPage: () => true, hasPermission: () => true }),
}))
vi.mock('vue-router', () => ({
  useRouter: () => ({ hasRoute: () => true, push }),
}))

function mountDialog(siteId: number | null) {
  return shallowMount(InventoryMappingDialog, {
    props: {
      modelValue: true,
      mapping: null,
      sources: [
        { id: 2, provider_id: 2, site_id: siteId, warehouse_code: '055', external_site_code: '' },
      ],
    },
    global: { renderStubDefaultSlot: true },
  })
}

describe('库存商品映射前置条件', () => {
  it('未绑定平台站点时阻止查询和提交，并提供设置入口', async () => {
    const dialog = mountDialog(null)
    const [source, record] = dialog.findAllComponents(AppSelect)
    source!.vm.$emit('update:modelValue', '2')
    source!.vm.$emit('change', '2')
    await dialog.get('form').trigger('submit')

    const notice = dialog.getComponent(AppDataState)
    expect(notice.props('title')).toBe('此仓库尚未绑定平台站点')
    expect(record!.props('disabled')).toBe(true)
    expect(getStock).not.toHaveBeenCalled()
    expect(createMapping).not.toHaveBeenCalled()
    notice.vm.$emit('action')
    expect(push).toHaveBeenCalledWith({
      name: 'managed-page-inventory_settings',
      query: { tab: 'source' },
    })
  })

  it('已绑定但没有当前范围的快照时提示从 ERP 刷新', async () => {
    getStock.mockResolvedValueOnce({ data: { stock_status: 'not_synced', results: [] } })
    const dialog = mountDialog(3)
    const [source, record] = dialog.findAllComponents(AppSelect)
    source!.vm.$emit('update:modelValue', '2')
    source!.vm.$emit('change', '2')
    await flushPromises()

    expect(getStock).toHaveBeenCalledWith(2, { keyword: undefined, page_size: 100 })
    expect(dialog.getComponent(AppDataState).props('title')).toBe('此仓库当前没有可用快照')
    expect(record!.props('disabled')).toBe(true)
  })
})
