// 这个文件负责：验证账号仓库展示、单仓启停、失败提示和切换连接。

import { flushPromises, mount } from '@vue/test-utils'
import axios from 'axios'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { useMessage } from '@/composables/useMessage'
import {
  getAvailableWarehouses,
  getOverseasWarehouseConnectionDetail,
  updateWarehouseStatus,
} from '@/modules/overseas-warehouse/api'
import type {
  AvailableWarehouse,
  OverseasWarehouseConnection,
} from '@/modules/overseas-warehouse/types'
import OverseasWarehouseConnectionDetail from '@/views/overseas-warehouse/OverseasWarehouseConnectionDetail.vue'

vi.mock('@/modules/overseas-warehouse/api', () => ({
  getAvailableWarehouses: vi.fn<typeof getAvailableWarehouses>(),
  getOverseasWarehouseConnectionDetail: vi.fn<typeof getOverseasWarehouseConnectionDetail>(),
  updateWarehouseStatus: vi.fn<typeof updateWarehouseStatus>(),
}))

const available = vi.mocked(getAvailableWarehouses)
const getDetail = vi.mocked(getOverseasWarehouseConnectionDetail)
const saveStatus = vi.mocked(updateWarehouseStatus)
const connection: OverseasWarehouseConnection = {
  id: 1,
  name: '元仓账号一',
  provider_code: 'yc',
  is_active: true,
  credentials_configured: true,
  created_at: '2026-11-30T10:00:00+08:00',
  updated_at: '2026-11-30T11:00:00+08:00',
}
const firstWarehouse = {
  warehouse_code: '055',
  name: 'YCTH-FULIN',
  site_code: 'TH',
  is_active: true,
}
const secondWarehouse = {
  warehouse_code: '003',
  name: '另一个站点的仓库',
  site_code: 'MY',
  is_active: false,
}
const secondConnection = { ...connection, id: 2, name: '元仓账号二' }

/** 构造账号仓库 GET 返回值。 */
function response(...warehouses: AvailableWarehouse[]) {
  return { code: 200, message: '仓库清单读取成功。', data: { warehouses } }
}

/** 用实际列表组件验收，弹窗外壳在测试中直接显示内容。 */
function mountDialog(canManage = true) {
  return mount(OverseasWarehouseConnectionDetail, {
    props: { modelValue: true, connectionId: connection.id, canManage },
    global: {
      stubs: {
        AppModal: { template: '<div><header><slot name="header" /></header><slot /></div>' },
      },
    },
  })
}

/** 点击真实的公共 Tab，方便检查只有切换后才会查询仓库。 */
function openWarehouses(view: ReturnType<typeof mountDialog>) {
  return view.get('[role="tab"]:last-child').trigger('click')
}

/** 按编码找到当前仓库的开关，前导零是编号的一部分。 */
function getWarehouseSwitch(view: ReturnType<typeof mountDialog>, code: string) {
  return view.get(`button[role="switch"][aria-label="启用仓库 ${code}"]`)
}

describe('海外仓连接详情', () => {
  beforeEach(() => {
    available.mockReset()
    saveStatus.mockReset()
    getDetail.mockReset().mockImplementation(async (id) => ({
      code: 200,
      message: '连接详情读取成功。',
      data: id === connection.id ? connection : secondConnection,
    }))
  })

  it('按接口原顺序展示不同站点的所有仓库，保留文本编码', async () => {
    let resolveWarehouses!: (data: ReturnType<typeof response>) => void
    available.mockReturnValueOnce(
      new Promise((resolve) => {
        resolveWarehouses = resolve
      }),
    )
    const view = mountDialog()
    await flushPromises()
    expect(view.get('[role="tabpanel"]').text()).toContain('元仓账号一')
    expect(available).not.toHaveBeenCalled()
    await openWarehouses(view)
    expect(view.text()).toContain('正在读取元仓仓库')
    expect(view.text()).not.toContain('共 0 个仓库')
    resolveWarehouses(
      response(firstWarehouse, secondWarehouse, {
        warehouse_code: '007',
        name: null,
        site_code: null,
        is_active: true,
      }),
    )
    await flushPromises()
    expect(available).toHaveBeenCalledExactlyOnceWith(1)
    expect(view.text()).toContain('共 3 个仓库')
    expect(
      view
        .findAll('li')
        .map((item) => [
          item.get('strong').text(),
          item.get('.warehouse-row-meta > span:first-child').text(),
          item.find('.app-status-badge').exists() ? item.get('.app-status-badge').text() : '',
        ]),
    ).toEqual([
      ['YCTH-FULIN', '编码 055', 'TH'],
      ['另一个站点的仓库', '编码 003', 'MY'],
      ['未命名仓库', '编码 007', ''],
    ])
    expect(view.find('form').exists()).toBe(false)
    expect(view.find('button[type="submit"]').exists()).toBe(false)
    await view.get('[role="tab"]:first-of-type').trigger('click')
    await openWarehouses(view)
    expect(available).toHaveBeenCalledTimes(1)
    expect(view.findAll('li')).toHaveLength(3)
    view.unmount()
  })

  it('单仓保存时只锁当前开关，刷新重开后仍能看到禁用状态并重新启用', async () => {
    const warehouse = { ...firstWarehouse, warehouse_code: '008' }
    const disabled = { ...warehouse, is_active: false }
    available.mockResolvedValueOnce(response(warehouse, secondWarehouse))
    available.mockResolvedValueOnce(response(disabled, secondWarehouse))
    let finishSave!: (value: Awaited<ReturnType<typeof updateWarehouseStatus>>) => void
    saveStatus.mockReturnValueOnce(
      new Promise((resolve) => {
        finishSave = resolve
      }),
    )
    saveStatus.mockResolvedValueOnce({ code: 200, message: '', data: warehouse })
    const view = mountDialog()
    await openWarehouses(view)
    await flushPromises()

    await getWarehouseSwitch(view, '008').trigger('click')
    expect(saveStatus).toHaveBeenCalledExactlyOnceWith(1, {
      warehouse_code: '008',
      is_active: false,
    })
    expect(getWarehouseSwitch(view, '008').attributes('disabled')).toBeDefined()
    expect(getWarehouseSwitch(view, '008').attributes('aria-checked')).toBe('true')
    expect(getWarehouseSwitch(view, '003').attributes('disabled')).toBeUndefined()
    finishSave({ code: 200, message: '', data: disabled })
    await flushPromises()
    expect(getWarehouseSwitch(view, '008').attributes('aria-checked')).toBe('false')
    expect(getWarehouseSwitch(view, '003').attributes('aria-checked')).toBe('false')

    await view.setProps({ modelValue: false })
    await view.setProps({ modelValue: true })
    await openWarehouses(view)
    await flushPromises()
    expect(available.mock.calls).toEqual([[1], [1]])
    expect(getWarehouseSwitch(view, '008').attributes('aria-checked')).toBe('false')
    await getWarehouseSwitch(view, '008').trigger('click')
    await flushPromises()
    expect(saveStatus).toHaveBeenLastCalledWith(1, { warehouse_code: '008', is_active: true })
    expect(getWarehouseSwitch(view, '008').attributes('aria-checked')).toBe('true')
    view.unmount()
  })

  it('保存失败保留原状态并显示后端提示', async () => {
    const reason = '请求期间连接已变更，请重新读取仓库。'
    available.mockResolvedValueOnce(response(firstWarehouse))
    saveStatus.mockRejectedValueOnce(
      new axios.AxiosError('保存失败', undefined, undefined, undefined, {
        status: 409,
        data: { errors: { code: 'connection_changed', message: reason } },
      } as import('axios').AxiosResponse),
    )
    const view = mountDialog()
    await openWarehouses(view)
    await flushPromises()
    await getWarehouseSwitch(view, '055').trigger('click')
    await flushPromises()
    expect(getWarehouseSwitch(view, '055').attributes('aria-checked')).toBe('true')
    expect(getWarehouseSwitch(view, '055').attributes('disabled')).toBeUndefined()
    expect(useMessage().messages.value[0]).toMatchObject({ type: 'error', text: reason })
    useMessage().clear()
    view.unmount()
  })

  it('换账号后忽略旧仓库的保存结果，即使两个账号的仓库编码相同', async () => {
    available.mockResolvedValue(response(firstWarehouse))
    let finishSave!: (value: Awaited<ReturnType<typeof updateWarehouseStatus>>) => void
    saveStatus.mockReturnValueOnce(
      new Promise((resolve) => {
        finishSave = resolve
      }),
    )
    const view = mountDialog()
    await openWarehouses(view)
    await flushPromises()
    await getWarehouseSwitch(view, '055').trigger('click')
    await view.setProps({ connectionId: secondConnection.id })
    await openWarehouses(view)
    await flushPromises()
    finishSave({ code: 200, message: '', data: { warehouse_code: '055', is_active: false } })
    await flushPromises()
    expect(getWarehouseSwitch(view, '055').attributes('aria-checked')).toBe('true')
    expect(getWarehouseSwitch(view, '055').attributes('disabled')).toBeUndefined()
    view.unmount()
  })

  it('切换连接立即清空原清单，并忽略迟到的旧连接数据', async () => {
    let resolveOld!: (data: ReturnType<typeof response>) => void
    available.mockResolvedValueOnce(response(firstWarehouse))
    available.mockReturnValueOnce(
      new Promise((resolve) => {
        resolveOld = resolve
      }),
    )
    available.mockResolvedValueOnce(response(firstWarehouse))
    const view = mountDialog()
    await openWarehouses(view)
    await flushPromises()
    expect(view.text()).toContain('YCTH-FULIN')
    let resolveOldDetail!: (
      data: Awaited<ReturnType<typeof getOverseasWarehouseConnectionDetail>>,
    ) => void
    getDetail.mockReturnValueOnce(
      new Promise((resolve) => {
        resolveOldDetail = resolve
      }),
    )
    await view.setProps({ connectionId: secondConnection.id })
    expect(view.text()).toContain('正在读取连接详情')
    expect(view.text()).not.toContain('元仓账号一')
    expect(view.text()).not.toContain('YCTH-FULIN')
    await openWarehouses(view)
    expect(view.text()).toContain('正在读取元仓仓库')
    await view.setProps({ connectionId: connection.id })
    await flushPromises()
    resolveOldDetail({ code: 200, message: '', data: secondConnection })
    await openWarehouses(view)
    resolveOld(response(secondWarehouse))
    await flushPromises()
    expect(available.mock.calls).toEqual([[1], [2], [1]])
    expect(getDetail.mock.calls).toEqual([[1], [2], [1]])
    expect(view.findAll('li')).toHaveLength(1)
    expect(view.get('li').text()).toContain('YCTH-FULIN')
    expect(view.text()).not.toContain('另一个站点的仓库')
    await view.get('[role="tab"]:first-of-type').trigger('click')
    expect(view.text()).toContain('元仓账号一')
    expect(view.text()).not.toContain('元仓账号二')
    view.unmount()
  })

  it('区分读取失败和空清单，重试时仍读取同一个账号', async () => {
    const reason = '查询期间连接已变更，请重新读取仓库。'
    available
      .mockRejectedValueOnce(
        new axios.AxiosError('读取失败', undefined, undefined, undefined, {
          status: 409,
          data: { errors: { code: 'connection_changed', message: reason } },
        } as import('axios').AxiosResponse),
      )
      .mockResolvedValueOnce(response())
    const view = mountDialog()
    await openWarehouses(view)
    await flushPromises()
    expect(view.text()).toContain('元仓仓库读取失败')
    expect(view.text()).toContain(reason)
    expect(view.text()).not.toContain('暂无可用仓库')
    expect(view.text()).not.toContain('共 0 个仓库')
    await view.get('[role="tabpanel"] button').trigger('click')
    await flushPromises()
    expect(available.mock.calls).toEqual([[1], [1]])
    expect(view.text()).toContain('该账号暂无可用仓库')
    expect(view.text()).toContain('共 0 个仓库')
    expect(view.text()).not.toContain('元仓仓库读取失败')
    view.unmount()
  })

  it('只读账号能查看基本信息和上海时区的时间，仓库 Tab 隐藏', async () => {
    const view = mountDialog(false)
    await flushPromises()
    expect(getDetail).toHaveBeenCalledExactlyOnceWith(1)
    expect(view.findAll('[role="tab"]').map((tab) => tab.text())).toEqual(['基本信息'])
    const fields = view.findAll('dd').map((field) => field.text())
    expect(fields).toEqual([
      '元仓账号一',
      '元仓',
      '已启用',
      '已配置',
      '2026/11/30 10:00:00',
      '2026/11/30 11:00:00',
    ])
    expect(available).not.toHaveBeenCalled()
    expect(saveStatus).not.toHaveBeenCalled()
    view.unmount()
  })
})
