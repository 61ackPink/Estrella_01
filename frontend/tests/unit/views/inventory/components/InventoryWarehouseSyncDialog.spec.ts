// @vitest-environment jsdom

import { flushPromises, shallowMount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { defineComponent } from 'vue'

import AppButton from '@/components/actions/AppButton.vue'
import AppDataState from '@/components/data-display/AppDataState.vue'
import AppSelect from '@/components/forms/AppSelect.vue'
import type * as InventoryApi from '@/modules/inventory/api'
import type {
  InventorySite,
  InventoryWarehouseSyncResult,
  InventoryWarehouseSyncRow,
} from '@/modules/inventory/types'
import InventoryWarehouseSyncDialog from '@/views/inventory/components/InventoryWarehouseSyncDialog.vue'

const api = vi.hoisted(() => ({
  confirmInventoryWarehouseSync:
    vi.fn<
      (
        ...params: Parameters<typeof InventoryApi.confirmInventoryWarehouseSync>
      ) => Promise<{ data: InventoryWarehouseSyncResult }>
    >(),
  listInventorySites: vi.fn<
    (...params: Parameters<typeof InventoryApi.listInventorySites>) => Promise<{
      data: {
        total_pages: number
        results: Pick<InventorySite, 'id' | 'name' | 'country_code' | 'provider_id' | 'is_active'>[]
      }
    }>
  >(),
  previewInventoryWarehouseSync:
    vi.fn<
      (
        ...params: Parameters<typeof InventoryApi.previewInventoryWarehouseSync>
      ) => Promise<ReturnType<typeof preview>>
    >(),
}))
vi.mock('@/modules/inventory/api', () => api)

const row: InventoryWarehouseSyncRow = {
  status: 'site_changed',
  warehouse_code: '055',
  warehouse_name: '测试仓',
  source_id: 2,
  current_warehouse_code: '055',
  group_site_code: 'TH',
  erp_site_code: 'TH',
  current_external_site_code: 'MY',
  current_site_id: 2,
  current_site_name: '马来西亚',
  current_is_active: true,
}

function preview(warehouses: InventoryWarehouseSyncRow[], previewedAt = new Date().toISOString()) {
  return {
    data: { provider_id: 2, preview_token: 'preview-proof', previewed_at: previewedAt, warehouses },
  }
}

function mountDialog() {
  return shallowMount(InventoryWarehouseSyncDialog, {
    props: {
      connection: {
        id: 4,
        provider_id: 2,
        name: '测试连接',
        code: 'test',
        adapter: 'yuancang',
        credential_profile: 'default',
        is_active: true,
        created_at: '',
        updated_at: '',
      },
    },
    global: {
      renderStubDefaultSlot: true,
      stubs: {
        AppModal: defineComponent({ template: '<div><slot /><slot name="footer" /></div>' }),
      },
    },
  })
}

beforeEach(() => {
  vi.resetAllMocks()
  api.listInventorySites.mockResolvedValue({
    data: {
      total_pages: 1,
      results: [
        { id: 2, name: '马来西亚', country_code: 'MY', provider_id: 2, is_active: true },
        { id: 3, name: '泰国', country_code: 'TH', provider_id: 2, is_active: true },
        { id: 4, name: '停用站点', country_code: 'TH', provider_id: 2, is_active: false },
      ],
    },
  })
})

describe('仓库同步弹窗', () => {
  it('分组预览并校验平台站点，只提交选中的操作，成功后通知设置页', async () => {
    api.previewInventoryWarehouseSync.mockResolvedValue(
      preview([
        row,
        { ...row, status: 'code_mismatch', warehouse_code: 'WH-2' },
        { ...row, status: 'missing', warehouse_code: 'WH-3', current_is_active: false },
      ]),
    )
    const applied: InventoryWarehouseSyncResult = {
      connection_id: 4,
      applied: [{ source_id: 2, warehouse_code: '055', action: 'bind_site' }],
    }
    api.confirmInventoryWarehouseSync.mockResolvedValue({ data: applied })
    const dialog = mountDialog()
    const confirm = dialog.findAllComponents(AppButton).at(-1)!
    await flushPromises()

    expect(api.previewInventoryWarehouseSync).toHaveBeenCalledWith(4)
    expect(dialog.text()).toContain('ERP 站点 TH')
    expect(dialog.text()).toContain('马来西亚')
    expect(dialog.text()).toContain('请人工核对')
    expect(dialog.findAll('.sync-choice')).toHaveLength(1)
    expect(confirm.props('disabled')).toBe(true)
    await dialog.get('button[aria-label="绑定站点 055"]').trigger('click')
    const select = dialog.getComponent(AppSelect)
    expect(select.props('options')).toEqual([{ value: '3', label: '泰国（TH）' }])
    expect(confirm.props('disabled')).toBe(true)
    select.vm.$emit('update:modelValue', '3')
    await flushPromises()
    expect(api.confirmInventoryWarehouseSync).not.toHaveBeenCalled()
    confirm.vm.$emit('click')
    await flushPromises()
    expect(api.confirmInventoryWarehouseSync).toHaveBeenCalledWith(4, {
      preview_token: 'preview-proof',
      actions: [{ warehouse_code: '055', action: 'bind_site', site_id: 3 }],
    })
    expect(dialog.emitted('applied')).toEqual([[applied]])
    dialog.unmount()
  })

  it('确认收到 409 时作废预览，重新预览后清空之前的选择', async () => {
    api.previewInventoryWarehouseSync.mockResolvedValue(preview([{ ...row, status: 'inactive' }]))
    api.confirmInventoryWarehouseSync.mockRejectedValue({
      isAxiosError: true,
      response: { status: 409, data: { message: '预览已失效' } },
    })
    const dialog = mountDialog()
    const [, retry, confirm] = dialog.findAllComponents(AppButton)
    await flushPromises()
    await dialog.get('button[aria-label="重新启用 055"]').trigger('click')
    confirm!.vm.$emit('click')
    await flushPromises()
    expect(dialog.getComponent(AppDataState).props('description')).toContain('请重新预览')
    expect(confirm!.props('disabled')).toBe(true)
    retry!.vm.$emit('click')
    await flushPromises()
    expect(dialog.get('.sync-choice').attributes('aria-pressed')).toBe('false')
    expect(confirm!.props('disabled')).toBe(true)
    dialog.unmount()
  })

  it('确认时提交缺失仓停用和返回仓启用', async () => {
    api.previewInventoryWarehouseSync.mockResolvedValue(
      preview([
        { ...row, status: 'missing', warehouse_code: '066', current_is_active: true },
        { ...row, status: 'inactive', warehouse_code: '077', current_is_active: false },
      ]),
    )
    const applied: InventoryWarehouseSyncResult = {
      connection_id: 4,
      applied: [
        { source_id: 6, warehouse_code: '066', action: 'disable' },
        { source_id: 7, warehouse_code: '077', action: 'enable' },
      ],
    }
    api.confirmInventoryWarehouseSync.mockResolvedValue({ data: applied })
    const dialog = mountDialog()
    await flushPromises()

    await dialog.get('button[aria-label="停用仓库 066"]').trigger('click')
    await dialog.get('button[aria-label="重新启用 077"]').trigger('click')
    dialog.findAllComponents(AppButton).at(-1)!.vm.$emit('click')
    await flushPromises()

    expect(api.confirmInventoryWarehouseSync).toHaveBeenCalledWith(4, {
      preview_token: 'preview-proof',
      actions: [
        { warehouse_code: '066', action: 'disable' },
        { warehouse_code: '077', action: 'enable' },
      ],
    })
    expect(dialog.emitted('applied')).toEqual([[applied]])
    dialog.unmount()
  })

  it.each([
    ['仓库清单为空', () => api.previewInventoryWarehouseSync.mockResolvedValue(preview([]))],
    [
      '仓库预览不可用',
      () =>
        api.previewInventoryWarehouseSync.mockResolvedValue(
          preview([row], new Date(Date.now() - 16 * 60_000).toISOString()),
        ),
    ],
    [
      '仓库预览不可用',
      () =>
        api.previewInventoryWarehouseSync.mockRejectedValue({
          isAxiosError: true,
          response: { status: 502, data: { message: 'ERP 仓库清单读取失败' } },
        }),
    ],
  ])('显示 %s 且禁用确认', async (title, arrange) => {
    arrange()
    const dialog = mountDialog()
    await flushPromises()
    expect(dialog.getComponent(AppDataState).props('title')).toBe(title)
    expect(dialog.findAllComponents(AppButton).at(-1)!.props('disabled')).toBe(true)
    expect(api.confirmInventoryWarehouseSync).not.toHaveBeenCalled()
    dialog.unmount()
  })
})
