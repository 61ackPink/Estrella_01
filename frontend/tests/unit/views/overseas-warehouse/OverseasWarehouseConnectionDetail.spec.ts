// 这个文件负责：验证账号仓库展示、单仓启停、失败提示和切换连接。

import { flushPromises, mount } from '@vue/test-utils'
import axios from 'axios'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { useMessage } from '@/composables/useMessage'
import {
  getAvailableWarehouses,
  getConnectionInventoryDefaults,
  getOverseasWarehouseConnectionDetail,
  saveConnectionWebAccount,
  syncConnectionWarehouses,
  testConnectionWebAccount,
  updateWarehouseStatus,
  updateConnectionInventoryDefaults,
} from '@/modules/overseas-warehouse/api'
import type {
  AvailableWarehouse,
  OverseasWarehouseConnection,
} from '@/modules/overseas-warehouse/types'
import OverseasWarehouseConnectionDetail from '@/views/overseas-warehouse/OverseasWarehouseConnectionDetail.vue'

vi.mock('@/modules/overseas-warehouse/api', () => ({
  getAvailableWarehouses: vi.fn<typeof getAvailableWarehouses>(),
  getConnectionInventoryDefaults: vi.fn<typeof getConnectionInventoryDefaults>(),
  updateConnectionInventoryDefaults: vi.fn<typeof updateConnectionInventoryDefaults>(),
  getOverseasWarehouseConnectionDetail: vi.fn<typeof getOverseasWarehouseConnectionDetail>(),
  saveConnectionWebAccount: vi.fn<typeof saveConnectionWebAccount>(),
  testConnectionWebAccount: vi.fn<typeof testConnectionWebAccount>(),
  syncConnectionWarehouses: vi.fn<typeof syncConnectionWarehouses>(),
  updateWarehouseStatus: vi.fn<typeof updateWarehouseStatus>(),
}))

const available = vi.mocked(getAvailableWarehouses)
const getDetail = vi.mocked(getOverseasWarehouseConnectionDetail)
const saveWebAccount = vi.mocked(saveConnectionWebAccount)
const testWebAccount = vi.mocked(testConnectionWebAccount)
const sync = vi.mocked(syncConnectionWarehouses)
const saveStatus = vi.mocked(updateWarehouseStatus)
const getDefaults = vi.mocked(getConnectionInventoryDefaults)
const updateDefaults = vi.mocked(updateConnectionInventoryDefaults)
const connection: OverseasWarehouseConnection = {
  id: 1,
  name: '元仓账号一',
  provider_code: 'yc',
  is_active: true,
  credentials_configured: true,
  web_account_configured: false,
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
const syncedAt = '2026-12-01T15:00:00+08:00'

/** 构造账号仓库 GET 返回值。 */
function response(...warehouses: AvailableWarehouse[]) {
  return {
    code: 200,
    message: '仓库清单读取成功。',
    data: { warehouses, synced_at: syncedAt as string | null },
  }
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
  return view.findAll('[role="tab"]')[1]!.trigger('click')
}

/** 按编码找到当前仓库的开关，前导零是编号的一部分。 */
function getWarehouseSwitch(view: ReturnType<typeof mountDialog>, code: string) {
  return view.get(`button[role="switch"][aria-label="启用仓库 ${code}"]`)
}

describe('海外仓连接详情', () => {
  beforeEach(() => {
    saveWebAccount.mockReset()
    testWebAccount.mockReset()
    useMessage().clear()
    available.mockReset()
    sync.mockReset()
    saveStatus.mockReset()
    getDefaults.mockReset().mockResolvedValue({
      code: 200,
      message: '',
      data: { default_site_code: null, default_warehouse_code: null },
    })
    updateDefaults.mockReset()
    getDetail.mockReset().mockImplementation(async (id) => ({
      code: 200,
      message: '连接详情读取成功。',
      data: id === connection.id ? connection : secondConnection,
    }))
  })

  it('用假凭据保存网页账号，清空表单，然后测试已保存账号并显示测试时间', async () => {
    saveWebAccount.mockResolvedValueOnce({
      code: 200, message: '网页采集账号已保存。',
      data: { web_account_configured: true, configured_at: syncedAt },
    })
    let finishTest!: (value: Awaited<ReturnType<typeof testConnectionWebAccount>>) => void
    testWebAccount.mockReturnValueOnce(new Promise((resolve) => { finishTest = resolve }))
    const view = mountDialog()
    await flushPromises()
    await view.get('[role="tab"]:last-child').trigger('click')
    const panel = view.get('[aria-label="网页采集"]')
    const username = panel.get<HTMLInputElement>('#warehouse-web-username')
    const password = panel.get<HTMLInputElement>('#warehouse-web-password')
    expect(panel.text()).toContain('未配置')
    expect(password.attributes('type')).toBe('password')
    expect(panel.find('button[type="button"]').exists()).toBe(false)
    await panel.get('form').trigger('submit')
    expect(saveWebAccount).not.toHaveBeenCalled()

    await username.setValue(' 示例账号 ')
    await password.setValue(' fake-password ')
    await panel.get('form').trigger('submit')
    await flushPromises()
    expect(saveWebAccount).toHaveBeenCalledExactlyOnceWith(1, { username: '示例账号', password: ' fake-password ' })
    expect(username.element.value).toBe('')
    expect(password.element.value).toBe('')
    expect(view.emitted('web-account-saved')).toEqual([[1, true]])
    expect(panel.text()).toContain('已配置')

    const testButton = panel.get('button[type="button"]')
    await testButton.trigger('click')
    expect(testButton.attributes('disabled')).toBeDefined()
    await testButton.trigger('click')
    expect(testWebAccount).toHaveBeenCalledExactlyOnceWith(1)
    finishTest({ code: 200, message: '网页采集账号测试成功。', data: { status: 'success', tested_at: syncedAt } })
    await flushPromises()
    expect(panel.get('time').attributes('datetime')).toBe(syncedAt)
    expect(panel.get('[role="status"]').text()).toContain('测试成功')

    testWebAccount.mockRejectedValueOnce(new axios.AxiosError('测试失败', undefined, undefined, undefined, {
      status: 400, data: { errors: { message: '网页登录未通过。' } },
    } as import('axios').AxiosResponse))
    await testButton.trigger('click')
    await flushPromises()
    expect(panel.find('time').exists()).toBe(false)
    expect(panel.text()).toContain('已配置')
    expect(useMessage().messages.value.find((item) => !item.leaving)).toMatchObject({
      type: 'error', text: '网页登录未通过。',
    })
    view.unmount()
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
    expect(sync).not.toHaveBeenCalled()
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
    await view.get('[role="tab"]:first-of-type').trigger('click')
    await openWarehouses(view)
    expect(available).toHaveBeenCalledTimes(1)
    expect(view.findAll('li')).toHaveLength(3)
    view.unmount()
  })

  it('初次打开只读清单，手动同步一次后再读仓库和同步时间', async () => {
    const unsynced = response()
    unsynced.data.synced_at = null
    let finishRead!: (value: ReturnType<typeof response>) => void
    available.mockResolvedValueOnce(unsynced).mockReturnValueOnce(
      new Promise((resolve) => {
        finishRead = resolve
      }),
    )
    let finishSync!: (value: Awaited<ReturnType<typeof syncConnectionWarehouses>>) => void
    sync.mockReturnValueOnce(
      new Promise((resolve) => {
        finishSync = resolve
      }),
    )
    const view = mountDialog()
    await openWarehouses(view)
    await flushPromises()
    expect(view.text()).toContain('尚未同步仓库')
    expect(view.text()).not.toContain('该账号暂无可用仓库')
    expect(available).toHaveBeenCalledExactlyOnceWith(1)
    expect(sync).not.toHaveBeenCalled()
    const button = view.get('button.warehouse-sync-action')
    await button.trigger('click')
    expect(button.attributes('disabled')).toBeDefined()
    await button.trigger('click')
    expect(sync).toHaveBeenCalledExactlyOnceWith(1)
    expect(available).toHaveBeenCalledTimes(1)
    finishSync({
      code: 200,
      message: '仓库同步成功。',
      data: { synced_at: syncedAt, warehouse_count: 1 },
    })
    await flushPromises()
    expect(available.mock.calls).toEqual([[1], [1]])
    expect(button.attributes('disabled')).toBeDefined()
    await button.trigger('click')
    expect(sync).toHaveBeenCalledExactlyOnceWith(1)
    finishRead(response(firstWarehouse))
    await flushPromises()
    expect(view.get('time').attributes('datetime')).toBe(syncedAt)
    expect(view.text()).toContain('编码 055')
    expect(button.attributes('disabled')).toBeUndefined()
    useMessage().clear()
    view.unmount()
  })

  it('同步失败时保留原清单和时间，展示后端错误', async () => {
    const reason = '元仓请求超时，请稍后重试。'
    available.mockResolvedValueOnce(response(firstWarehouse))
    sync.mockRejectedValueOnce(
      new axios.AxiosError('同步失败', undefined, undefined, undefined, {
        status: 504,
        data: { errors: { code: 'yc_timeout', message: reason } },
      } as import('axios').AxiosResponse),
    )
    const view = mountDialog()
    await openWarehouses(view)
    await flushPromises()
    await view.get('button.warehouse-sync-action').trigger('click')
    await flushPromises()
    expect(available).toHaveBeenCalledExactlyOnceWith(1)
    expect(view.get('time').attributes('datetime')).toBe(syncedAt)
    expect(view.text()).toContain('编码 055')
    expect(useMessage().messages.value[0]).toMatchObject({ type: 'error', text: reason })
    useMessage().clear()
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
    await view.get('.app-data-state button').trigger('click')
    await flushPromises()
    expect(available.mock.calls).toEqual([[1], [1]])
    expect(view.text()).toContain('该账号暂无可用仓库')
    expect(view.text()).toContain('共 0 个仓库')
    expect(view.text()).not.toContain('元仓仓库读取失败')
    view.unmount()
  })

  it('只读账号能查看基本信息和保存值，不能读取清单或同步仓库', async () => {
    getDefaults.mockResolvedValueOnce({
      code: 200,
      message: '',
      data: { default_site_code: 'TH', default_warehouse_code: '055' },
    })
    const view = mountDialog(false)
    await flushPromises()
    expect(getDetail).toHaveBeenCalledExactlyOnceWith(1)
    expect(view.findAll('[role="tab"]').map((tab) => tab.text())).toEqual(['基本信息', '仓库', '网页采集'])
    const fields = view.findAll('dd').map((field) => field.text())
    expect(fields).toEqual([
      '元仓账号一',
      '元仓',
      '已启用',
      '已配置',
      '2026/11/30 10:00:00',
      '2026/11/30 11:00:00',
    ])
    await openWarehouses(view)
    await flushPromises()
    expect(getDefaults).toHaveBeenCalledExactlyOnceWith(1)
    expect(view.findAll('dd').map((field) => field.text())).toEqual(['055'])
    expect(view.find('.warehouse-default-action').exists()).toBe(false)
    expect(available).not.toHaveBeenCalled()
    expect(view.find('.warehouse-sync-action').exists()).toBe(false)
    expect(sync).not.toHaveBeenCalled()
    expect(saveStatus).not.toHaveBeenCalled()
    await view.get('[role="tab"]:last-child').trigger('click')
    const webPanel = view.get('[aria-label="网页采集"]')
    expect(webPanel.text()).toContain('未配置')
    expect(webPanel.find('form').exists()).toBe(false)
    expect(testWebAccount).not.toHaveBeenCalled()
    view.unmount()
  })

  it('在行内设置默认仓，回读后可取消，保留编码前导零', async () => {
    const th = { ...firstWarehouse, warehouse_code: '008' }
    const my = { ...firstWarehouse, warehouse_code: '006', site_code: 'MY' }
    const noSite = { ...firstWarehouse, warehouse_code: '004', site_code: null }
    available.mockResolvedValue(response(th, my, secondWarehouse, noSite))
    let saved: Awaited<ReturnType<typeof getConnectionInventoryDefaults>>['data'] = {
      default_site_code: 'TH',
      default_warehouse_code: '008',
    }
    getDefaults.mockImplementation(async () => ({ code: 200, message: '', data: saved }))
    updateDefaults.mockImplementation(async (_id, data) => {
      saved = data
      return { code: 200, message: '', data }
    })
    const view = mountDialog()
    await openWarehouses(view)
    await flushPromises()
    const [first, second, disabled, missingSite] = view.findAll('.warehouse-row')
    expect(view.find('form').exists()).toBe(false)
    expect(view.findAll('[role="switch"]')).toHaveLength(4)
    expect(first!.get('.warehouse-default-action').text()).toBe('取消默认')
    expect(second!.get('.warehouse-default-action').text()).toBe('设为默认')
    expect(disabled!.find('.warehouse-default-action').exists()).toBe(false)
    expect(missingSite!.get('.warehouse-default-action').attributes('disabled')).toBeDefined()
    await second!.get('.warehouse-default-action').trigger('click')
    await flushPromises()
    expect(first!.get('.warehouse-default-action').text()).toBe('设为默认')
    expect(second!.findAll('.app-status-badge').map((badge) => badge.text())).toEqual([
      'MY',
      '默认',
    ])
    view.unmount()
    const reopened = mountDialog()
    await openWarehouses(reopened)
    await flushPromises()
    const action = reopened.findAll('.warehouse-row')[1]!.get('.warehouse-default-action')
    expect(action.text()).toBe('取消默认')
    await action.trigger('click')
    await flushPromises()
    expect(action.text()).toBe('设为默认')
    expect(updateDefaults.mock.calls).toEqual([
      [1, { default_site_code: 'MY', default_warehouse_code: '006' }],
      [1, { default_site_code: null, default_warehouse_code: null }],
    ])
    reopened.unmount()
  })

  it('保存失败保留原标记，已禁用的原默认仓仍可取消', async () => {
    const reason = '该仓库不在所选地区的可用仓库中。'
    available.mockResolvedValue(response(firstWarehouse, secondWarehouse))
    getDefaults.mockResolvedValueOnce({
      code: 200,
      message: '',
      data: { default_site_code: 'MY', default_warehouse_code: '003' },
    })
    const view = mountDialog()
    await openWarehouses(view)
    await flushPromises()
    let rejectSave!: (error: unknown) => void
    updateDefaults.mockReturnValueOnce(
      new Promise((_resolve, reject) => {
        rejectSave = reject
      }),
    )
    const [newAction, oldAction] = view.findAll('.warehouse-default-action')
    expect(oldAction!.text()).toBe('取消默认')
    await newAction!.trigger('click')
    expect(oldAction!.attributes('disabled')).toBeDefined()
    expect(getWarehouseSwitch(view, '003').attributes('disabled')).toBeUndefined()
    rejectSave(
      new axios.AxiosError('保存失败', undefined, undefined, undefined, {
        status: 400,
        data: { errors: { code: 'default_warehouse_unavailable', message: reason } },
      } as import('axios').AxiosResponse),
    )
    await flushPromises()
    expect(useMessage().messages.value[0]).toMatchObject({ text: reason, type: 'error' })
    expect(oldAction!.text()).toBe('取消默认')
    expect(oldAction!.attributes('disabled')).toBeUndefined()
    expect(newAction!.text()).toBe('设为默认')
    useMessage().clear()
    view.unmount()
  })
})
