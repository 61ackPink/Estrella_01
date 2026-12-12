// 这个文件负责：用模拟接口检查海外仓连接操作和账号仓库入口。

import { flushPromises, mount } from '@vue/test-utils'
import axios from 'axios'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import AppDataRegion from '@/components/data-display/AppDataRegion.vue'
import { useMessage } from '@/composables/useMessage'
import {
  createOverseasWarehouseConnection,
  deleteOverseasWarehouseConnection,
  getAvailableWarehouses,
  getConnectionInventoryDefaults,
  getOverseasWarehouseConnectionDetail,
  getOverseasWarehouseConnectionList,
  saveConnectionWebAccount,
  syncConnectionBundles,
  testOverseasWarehouseConnection,
  testConnectionWebAccount,
  updateOverseasWarehouseConnection,
  updateWarehouseStatus,
} from '@/modules/overseas-warehouse/api'
import type { OverseasWarehouseConnectionListData } from '@/modules/overseas-warehouse/types'
import { pageComponentRegistry } from '@/router/pageComponents'
import OverseasWarehouseConfigurationView from '@/views/overseas-warehouse/OverseasWarehouseConfigurationView.vue'

vi.mock('@/config/app', () => ({ appConfig: { apiBaseUrl: 'http://localhost' } }))
vi.mock('@/modules/overseas-warehouse/api', () => ({
  getOverseasWarehouseConnectionList: vi.fn<typeof getOverseasWarehouseConnectionList>(),
  createOverseasWarehouseConnection: vi.fn<typeof createOverseasWarehouseConnection>(),
  deleteOverseasWarehouseConnection: vi.fn<typeof deleteOverseasWarehouseConnection>(),
  getAvailableWarehouses: vi.fn<typeof getAvailableWarehouses>(),
  getConnectionInventoryDefaults: vi.fn<typeof getConnectionInventoryDefaults>(),
  updateWarehouseStatus: vi.fn<typeof updateWarehouseStatus>(),
  getOverseasWarehouseConnectionDetail: vi.fn<typeof getOverseasWarehouseConnectionDetail>(),
  saveConnectionWebAccount: vi.fn<typeof saveConnectionWebAccount>(),
  syncConnectionBundles: vi.fn<typeof syncConnectionBundles>(),
  testConnectionWebAccount: vi.fn<typeof testConnectionWebAccount>(),
  updateOverseasWarehouseConnection: vi.fn<typeof updateOverseasWarehouseConnection>(),
  testOverseasWarehouseConnection: vi.fn<typeof testOverseasWarehouseConnection>(),
}))
const hasPermission = vi.hoisted(() => vi.fn<(code: string) => boolean>())
vi.mock('@/stores/permission', () => ({ usePermissionStore: () => ({ hasPermission }) }))
const getList = vi.mocked(getOverseasWarehouseConnectionList)
const createConnection = vi.mocked(createOverseasWarehouseConnection)
const updateConnection = vi.mocked(updateOverseasWarehouseConnection)
const testConnection = vi.mocked(testOverseasWarehouseConnection)
const deleteConnection = vi.mocked(deleteOverseasWarehouseConnection)

/** 构造带分页信息的模拟响应。传空名称时模拟空库。 */
function listResponse(name: string, page = 1) {
  const data: OverseasWarehouseConnectionListData = {
    count: name ? 21 : 0,
    page,
    page_size: 20,
    total_pages: name ? 2 : 1,
    results: name
      ? [
          {
            id: page,
            name,
            provider_code: 'yc',
            is_active: page === 1,
            credentials_configured: page === 1,
            web_account_configured: false,
            created_at: '2026-11-30T10:00:00+08:00',
            updated_at: '2026-11-30T10:00:00+08:00',
          },
        ]
      : [],
  }
  return { code: 200, message: '获取列表成功。', data }
}

/** 保留真实表单和列表，用简单外壳代替依赖浏览器焦点和断点的部分。 */
function mountView() {
  return mount(OverseasWarehouseConfigurationView, {
    global: {
      stubs: {
        teleport: true,
        AppModal: {
          props: ['modelValue', 'suspended'],
          template:
            '<div v-if="modelValue" v-show="!suspended"><slot /><slot name="footer" /></div>',
        },
      },
    },
  })
}

/** 打开指定连接的三点菜单，返回它的选项范围。 */
async function openConnectionActions(view: ReturnType<typeof mountView>, name: string) {
  const trigger = `button[aria-label="连接快捷操作：${name}"]`
  const menu = view.findAll('li').find((row) => row.find(trigger).exists())
  if (!menu) throw new Error(`找不到连接的快捷操作：${name}`)
  await menu.get(trigger).trigger('click')
  return menu
}

describe('海外仓连接只读列表', () => {
  beforeEach(() => {
    getList.mockReset()
    hasPermission.mockReset().mockImplementation((code) => code === 'overseas_warehouse.view')
  })

  it('用查看权限登记动态组件', async () => {
    const definition = pageComponentRegistry['overseas-warehouse-configuration']!
    expect(definition.permissionCode).toBe('integrations.connection.view')
    expect(definition.alternativePermissionCode).toBe('overseas_warehouse.view')
    expect(await definition.component()).toHaveProperty(
      'default',
      (await import('@/views/overseas-warehouse/OverseasWarehouseWorkspace.vue')).default,
    )
  })

  it('首次加载后展示连接名称、服务商和两类状态', async () => {
    getList.mockResolvedValueOnce(listResponse('元仓主账号'))
    const view = mountView()
    expect(view.text()).toContain('正在加载海外仓连接')
    const stats = view.get('header [aria-label="海外仓连接统计"]')
    expect(stats.get('dd').text()).toBe('—')
    await flushPromises()
    expect(stats.get('dt').text()).toBe('连接总数')
    expect(stats.get('dd').text()).toBe('21')
    expect(view.text()).not.toContain('新增连接')
    expect(view.text()).not.toContain('同步组合')
    expect(view.find('button[aria-label^="查看仓库"]').exists()).toBe(false)
    expect(view.get('.connection-row .connection-detail-trigger').attributes('aria-label'))
      .toBe('查看连接详情：元仓主账号')
    expect(view.find('button[aria-label^="连接快捷操作"]').exists()).toBe(false)
    expect(getList).toHaveBeenCalledExactlyOnceWith({ page: 1, page_size: 20 })
    for (const field of ['元仓主账号', '元仓', '已启用', '已保存']) {
      expect(view.get('li').text()).toContain(field)
    }
    expect(view.get('section[aria-label="元仓主账号的开放平台 API"]').text()).toBe('开放平台 API已保存')
    expect(view.get('section[aria-label="元仓主账号的网页采集"]').text()).toBe('网页采集未配置')
    view.unmount()
  })

  it('翻页失败时保留原页，翻页成功后刷新新页', async () => {
    getList.mockResolvedValueOnce(listResponse('元仓主账号'))
    getList.mockRejectedValueOnce(new Error('模拟网络错误'))
    getList.mockResolvedValueOnce(listResponse('元仓备用账号', 2))
    getList.mockResolvedValueOnce(listResponse('元仓备用账号已更新', 2))
    const view = mountView()
    await flushPromises()
    await view.get('button[aria-label="下一页"]').trigger('click')
    await flushPromises()
    expect(view.text()).toContain('元仓主账号')
    expect(view.text()).toContain('1 / 2')

    await view.get('button[aria-label="下一页"]').trigger('click')
    await flushPromises()
    expect(view.text()).toContain('2 / 2')
    expect(view.get('li').text()).toContain('已停用')
    expect(view.get('li').text()).toContain('未配置')
    expect(view.text()).toContain('元仓备用账号')

    await view.get('button[aria-label="刷新海外仓连接"]').trigger('click')
    await flushPromises()
    expect(getList).toHaveBeenLastCalledWith({ page: 2, page_size: 20 })
    expect(view.text()).toContain('元仓备用账号已更新')
    view.unmount()
  })

  it('手动刷新同一页时保留内容，成功后只触发过渡', async () => {
    useMessage().clear()
    const response = listResponse('元仓主账号')
    let finishRefresh!: (value: typeof response) => void
    getList.mockResolvedValueOnce(response).mockReturnValueOnce(
      new Promise((resolve) => { finishRefresh = resolve }),
    )
    const view = mountView()
    await flushPromises()
    const region = view.getComponent(AppDataRegion)
    const version = region.props('contentKey')
    const refresh = view.get('button[aria-label="刷新海外仓连接"]')
    await refresh.trigger('click')
    expect(getList).toHaveBeenCalledTimes(2)
    expect(refresh.attributes('disabled')).toBeDefined()
    expect(region.props('loading')).toBe(false)
    expect(region.props('updating')).toBe(true)
    expect(region.props('contentKey')).toBe(version)
    expect(view.get('li').text()).toContain('元仓主账号')

    finishRefresh(response)
    await flushPromises()
    expect(region.props('contentKey')).not.toBe(version)
    expect(region.props('updating')).toBe(false)
    expect(useMessage().messages.value.some((item) => !item.leaving)).toBe(false)
    view.unmount()
  })

  it('首次请求失败后可重试，并区分空列表', async () => {
    getList.mockRejectedValueOnce(new Error('模拟网络错误'))
    getList.mockResolvedValueOnce(listResponse(''))
    const view = mountView()
    await flushPromises()
    expect(view.text()).toContain('海外仓连接加载失败')
    const retry = view.findAll('button').find((button) => button.text() === '重新加载')
    expect(retry).toBeDefined()
    await retry?.trigger('click')
    await flushPromises()
    expect(view.text()).toContain('暂无海外仓连接')
    expect(view.text()).toContain('共 0 条连接')
    expect(view.get('[aria-label="海外仓连接统计"] dd').text()).toBe('0')
    view.unmount()
  })
})

it.each([true, false])(
  '通过整行按钮打开详情，管理权限为 %s 时显示对应的 Tab',
  async (canManage) => {
    getList.mockReset().mockResolvedValueOnce(listResponse('元仓主账号'))
    hasPermission.mockImplementation(
      (code) =>
        code === 'overseas_warehouse.view' ||
        (canManage && code === 'overseas_warehouse.manage_connections'),
    )
    const getDetail = vi.mocked(getOverseasWarehouseConnectionDetail)
    getDetail.mockReset().mockResolvedValueOnce({
      code: 200,
      message: '连接详情读取成功。',
      data: listResponse('详情接口中的名称').data.results[0]!,
    })
    const available = vi.mocked(getAvailableWarehouses)
    vi.mocked(getConnectionInventoryDefaults).mockResolvedValue({
      code: 200,
      message: '',
      data: { default_site_code: null, default_warehouse_code: null },
    })
    available.mockReset().mockResolvedValueOnce({
      code: 200,
      message: '仓库清单读取成功。',
      data: {
        synced_at: '2026-12-01T15:00:00+08:00',
        warehouses: [
          { warehouse_code: '055', name: 'YCTH-FULIN', site_code: 'TH', is_active: true },
        ],
      },
    })
    const view = mountView()
    await flushPromises()
    expect(available).not.toHaveBeenCalled()
    expect(view.text()).not.toContain('库存默认账号')
    if (canManage) await openConnectionActions(view, '元仓主账号')
    expect(getDetail).not.toHaveBeenCalled()
    await view.get('.connection-row .connection-detail-trigger').trigger('click')
    await flushPromises()
    expect(getDetail).toHaveBeenCalledExactlyOnceWith(1)
    expect(view.get('[role="tabpanel"]').text()).toContain('详情接口中的名称')
    expect(available).not.toHaveBeenCalled()
    const tabs = view.findAll('[role="tab"]')
    expect(tabs.map((tab) => tab.text())).toEqual(
      canManage ? ['基本信息', '仓库', '组合'] : ['基本信息', '仓库'],
    )
    if (canManage) {
      await tabs[1]!.trigger('click')
      await flushPromises()
    }
    expect(available.mock.calls).toEqual(canManage ? [[1]] : [])
    expect(
      view.findAll('.account-warehouse-list li').map((item) => item.get('strong').text()),
    ).toEqual(canManage ? ['YCTH-FULIN'] : [])
    view.unmount()
  },
)

describe('同步网页采集组合', () => {
  it('仅启用且已保存网页账号的连接可同步，使用后端统计和错误提示', async () => {
    hasPermission.mockImplementation(() => true)
    const list = listResponse('元仓主账号')
    const primary = list.data.results[0]!
    primary.web_account_configured = true
    list.data.results.push(
      { ...primary, id: 2, name: '备用账号' },
      { ...primary, id: 3, name: '未配置账号', web_account_configured: false },
      { ...primary, id: 4, name: '停用账号', is_active: false },
    )
    getList.mockReset().mockResolvedValueOnce(list)
    const getDetail = vi.mocked(getOverseasWarehouseConnectionDetail).mockReset()
    for (const index of [2, 3, 0, 1, 0]) {
      getDetail.mockResolvedValueOnce({ code: 200, message: '', data: list.data.results[index]! })
    }
    const response = {
      code: 200,
      message: '组合同步成功。',
      data: { count: 33, created_count: 0, updated_count: 0, unchanged_count: 33 },
    }
    let completeSync!: (value: typeof response) => void
    const sync = vi.mocked(syncConnectionBundles).mockReset()
      .mockReturnValueOnce(new Promise((resolve) => { completeSync = resolve }))
      .mockRejectedValueOnce(new axios.AxiosError('同步失败', undefined, undefined, undefined, {
        data: { errors: { message: '元仓请求超时，请稍后重试。' } },
      } as import('axios').AxiosResponse))
    const view = mountView()
    await flushPromises()
    expect(view.text()).not.toContain('同步组合')

    /** 打开指定连接的组合页签，方便检查不同连接的按钮状态。 */
    async function openBundles(name: string) {
      await view.get(`button[aria-label="查看连接详情：${name}"]`).trigger('click')
      await flushPromises()
      await view.findAll('[role="tab"]').find((tab) => tab.text() === '组合')!.trigger('click')
      return view.get('[role="tabpanel"][aria-label="组合"]')
    }

    for (const name of ['未配置账号', '停用账号']) {
      const panel = await openBundles(name)
      expect(panel.text()).toContain(name === '未配置账号' ? '请先保存网页采集账号' : '请先启用这条连接')
      const disabled = panel.get('button')
      expect(disabled.attributes('disabled')).toBeDefined()
      await disabled.trigger('click')
    }
    expect(sync).not.toHaveBeenCalled()
    let button = (await openBundles('元仓主账号')).get('button')
    await button.trigger('click')
    expect(button.text()).toBe('同步中')
    expect(button.attributes('disabled')).toBeDefined()
    await button.trigger('click')
    const backup = (await openBundles('备用账号')).get('button')
    expect(backup.attributes('disabled')).toBeUndefined()
    button = (await openBundles('元仓主账号')).get('button')
    expect(button.text()).toBe('同步中')
    expect(sync).toHaveBeenCalledExactlyOnceWith(primary.id)
    completeSync(response)
    await flushPromises()
    expect(useMessage().messages.value[0]).toMatchObject({
      type: 'success', text: '采集 33 条，新增 0 条，更新 0 条，未变化 33 条',
    })
    expect(button.attributes('disabled')).toBeUndefined()
    await button.trigger('click')
    await flushPromises()
    expect(useMessage().messages.value[0]).toMatchObject({
      type: 'error', text: '元仓请求超时，请稍后重试。',
    })
    expect(button.attributes('disabled')).toBeUndefined()
    view.unmount()
  })
})

describe('编辑海外仓连接', () => {
  beforeEach(() => {
    getList.mockReset().mockResolvedValue(listResponse('元仓主账号'))
    updateConnection.mockReset()
    hasPermission.mockImplementation((code) => code === 'overseas_warehouse.manage_connections')
  })

  it('从各自的接入卡片打开表单，网页账号保存后清空输入并从卡片测试', async () => {
    hasPermission.mockImplementation(() => true)
    const original = listResponse('元仓主账号')
    const connection = original.data.results[0]!
    connection.credentials_configured = false
    const saved = { ...connection, web_account_configured: true }
    getList.mockResolvedValueOnce(original).mockResolvedValue({
      ...original,
      data: { ...original.data, results: [saved] },
    })
    const saveWeb = vi.mocked(saveConnectionWebAccount).mockReset().mockResolvedValue({
      code: 200, message: '网页采集账号已保存。',
      data: { web_account_configured: true, configured_at: saved.updated_at },
    })
    const testWeb = vi.mocked(testConnectionWebAccount).mockReset().mockResolvedValueOnce({
      code: 200, message: '网页采集账号测试成功。',
      data: { status: 'success', tested_at: saved.updated_at },
    }).mockRejectedValueOnce(new axios.AxiosError('测试失败', undefined, undefined, undefined, {
      data: { errors: { message: '网页登录未通过。' } },
    } as import('axios').AxiosResponse))
    const view = mountView()
    await flushPromises()
    const apiCard = 'section[aria-label="元仓主账号的开放平台 API"]'
    const webCard = 'section[aria-label="元仓主账号的网页采集"]'
    expect(view.findAll('.connection-row > .connection-access-row')).toHaveLength(2)
    await view.get(`${apiCard} button`).trigger('click')
    expect(view.find('#warehouse-connection-app_key').exists()).toBe(true)
    await view.findAll('button').find((button) => button.text() === '取消')!.trigger('click')

    expect(view.get(webCard).text()).toContain('未配置')
    await view.get(`${webCard} button`).trigger('click')
    const webForm = view.get('#warehouse-web-account-form')
    await webForm.trigger('submit')
    expect(saveWeb).not.toHaveBeenCalled()
    expect(view.get('#warehouse-web-password').attributes('type')).toBe('password')
    await view.get('#warehouse-web-username').setValue(' 示例账号 ')
    await view.get('#warehouse-web-password').setValue(' fake-password ')
    await webForm.trigger('submit')
    await flushPromises()
    expect(saveWeb).toHaveBeenCalledExactlyOnceWith(saved.id, { username: '示例账号', password: ' fake-password ' })
    expect(view.find('#warehouse-web-account-form').exists()).toBe(false)
    expect(view.get(webCard).text()).toContain('已保存')

    await view.get(`${webCard} button[aria-haspopup="dialog"]`).trigger('click')
    expect(view.get<HTMLInputElement>('#warehouse-web-username').element.value).toBe('')
    expect(view.get<HTMLInputElement>('#warehouse-web-password').element.value).toBe('')
    await view.findAll('button').find((button) => button.text() === '取消')!.trigger('click')
    const test = view.get(`${webCard} [aria-label="测试连接（网页采集）"]`)
    await test.trigger('click')
    await flushPromises()
    expect(testWeb).toHaveBeenCalledExactlyOnceWith(saved.id)
    expect(view.get(`${webCard} time`).attributes('datetime')).toBe(saved.updated_at)
    await test.trigger('click')
    await flushPromises()
    expect(view.find(`${webCard} time`).exists()).toBe(false)
    expect(useMessage().messages.value[0]).toMatchObject({ type: 'error', text: '网页登录未通过。' })
    expect(view.find('[role="tabpanel"]').exists()).toBe(false)
    view.unmount()
  })

  it('API 凭据保存成功后在列表回显，并直接从对应卡片发起测试', async () => {
    hasPermission.mockImplementation(() => true)
    const initial = listResponse('元仓主账号')
    const saved = { ...initial.data.results[0]! }
    initial.data.results[0]!.credentials_configured = false
    getList.mockResolvedValueOnce(initial)
    updateConnection.mockResolvedValueOnce({ code: 200, message: '保存成功。', data: saved })
    testConnection.mockReset().mockResolvedValueOnce({
      code: 200, message: '', data: { status: 'success', tested_at: saved.updated_at },
    })
    const view = mountView()
    await flushPromises()
    const card = 'section[aria-label="元仓主账号的开放平台 API"]'
    expect(view.get(card).text()).toContain('未配置')
    await view.get(`${card} button`).trigger('click')
    await view.get('#warehouse-connection-app_key').setValue('fake-key')
    await view.get('#warehouse-connection-app_secret').setValue('fake-secret')
    await view.get('#warehouse-connection-form').trigger('submit')
    await flushPromises()
    expect(updateConnection).toHaveBeenCalledExactlyOnceWith(saved.id, {
      app_key: 'fake-key', app_secret: 'fake-secret',
    })
    expect(view.get(card).text()).toContain('已保存')
    const test = view.get(`${card} [aria-label="测试连接（开放平台 API）"]`)
    expect(test.attributes('title')).toBe('测试连接')
    await test.trigger('click')
    await flushPromises()
    expect(testConnection).toHaveBeenCalledExactlyOnceWith(saved.id)
    view.unmount()
  })

  /** 模拟列表加载完成后，点击已有连接上的编辑入口。 */
  async function openEditForm() {
    const view = mountView()
    await flushPromises()
    const menu = await openConnectionActions(view, '元仓主账号')
    await menu.findAll('[role="option"]')[0]!.trigger('click')
    return view
  }

  it('编辑基本信息仅显示并提交名称和启用状态', async () => {
    const refreshed = listResponse('元仓新名称')
    updateConnection.mockResolvedValueOnce({
      code: 200,
      message: '海外仓连接已修改。',
      data: refreshed.data.results[0]!,
    })
    getList.mockResolvedValueOnce(listResponse('元仓主账号')).mockResolvedValueOnce(refreshed)
    const view = await openEditForm()
    expect(view.find('#warehouse-connection-provider').exists()).toBe(false)
    expect(view.get<HTMLInputElement>('#warehouse-connection-name').element.value).toBe(
      '元仓主账号',
    )
    expect(view.get('#warehouse-connection-active').attributes('aria-checked')).toBe('true')
    expect(view.find('input[type="password"]').exists()).toBe(false)

    await view.get('form').trigger('submit')
    expect(updateConnection).not.toHaveBeenCalled()
    await view.get('#warehouse-connection-name').setValue(' 元仓新名称 ')
    await view.get('#warehouse-connection-active').trigger('click')
    await view.get('form').trigger('submit')
    await flushPromises()
    expect(updateConnection).toHaveBeenCalledWith(1, { name: '元仓新名称', is_active: false })
    expect(getList).toHaveBeenCalledTimes(2)
    expect(view.get('li').text()).toContain('元仓新名称')
    expect(view.find('form').exists()).toBe(false)
    view.unmount()
  })

  it('只填一项时拒绝提交，成对填写时保留凭据原文并显示后端错误', async () => {
    updateConnection.mockRejectedValueOnce(
      new axios.AxiosError('保存失败', undefined, undefined, undefined, {
        data: { errors: { app_secret: ['请检查 App Secret。'] } },
      } as import('axios').AxiosResponse),
    )
    const view = mountView()
    await flushPromises()
    await view.get('button[aria-label="修改 元仓主账号 的 开放平台 API"]').trigger('click')
    expect(view.find('#warehouse-connection-name').exists()).toBe(false)
    expect(view.find('#warehouse-connection-active').exists()).toBe(false)
    expect(view.get<HTMLInputElement>('#warehouse-connection-app_key').element.value).toBe('')
    const secret = view.get('#warehouse-connection-app_secret')
    Object.assign(secret.element, { scrollIntoView: () => undefined })
    await view.get('#warehouse-connection-app_key').setValue(' fake-new-key ')
    await view.get('form').trigger('submit')
    await flushPromises()
    expect(view.text()).toContain('请填写 App Secret。')
    expect(updateConnection).not.toHaveBeenCalled()

    await secret.setValue('fake-new-secret')
    await view.get('form').trigger('submit')
    await flushPromises()
    expect(updateConnection).toHaveBeenCalledWith(1, {
      app_key: ' fake-new-key ',
      app_secret: 'fake-new-secret',
    })
    expect(view.text()).toContain('请检查 App Secret。')
    expect(getList).toHaveBeenCalledTimes(1)
    view.unmount()
  })
})

describe('测试已保存的海外仓连接', () => {
  beforeEach(() => {
    const response = listResponse('元仓主账号')
    response.data.results.push(...listResponse('元仓停用账号', 2).data.results)
    getList.mockReset().mockResolvedValue(response)
    testConnection.mockReset()
    response.data.results[1]!.credentials_configured = true
    hasPermission.mockImplementation(() => true)
  })

  /** 找到指定连接的 API 卡片测试按钮。 */
  function getApiTest(view: ReturnType<typeof mountView>, name: string) {
    return view.get(`section[aria-label="${name}的开放平台 API"] [aria-label="测试连接（开放平台 API）"]`)
  }

  it('三点菜单只显示编辑和删除，卡片测试期间防重复并显示后端时间', async () => {
    const response = {
      code: 200,
      message: '连接测试成功。',
      data: { status: 'success' as const, tested_at: '2026-11-30T10:06:00+08:00' },
    }
    let resolveTest!: (value: typeof response) => void
    testConnection.mockReturnValueOnce(
      new Promise((resolve) => {
        resolveTest = resolve
      }),
    )
    const view = mountView()
    await flushPromises()
    const menu = await openConnectionActions(view, '元仓主账号')
    expect(menu.findAll('[role="option"]').map((option) => option.text())).toEqual(['编辑基本信息', '删除连接'])
    const testing = getApiTest(view, '元仓主账号')
    await testing.trigger('click')
    const startMessage = useMessage().messages.value[0]
    expect(startMessage).toMatchObject({ type: 'info', text: '元仓主账号 开始测试' })
    expect(testing.attributes('disabled')).toBeDefined()
    await testing.trigger('click')
    expect(testConnection).toHaveBeenCalledExactlyOnceWith(1)
    expect(useMessage().messages.value[0]).toBe(startMessage)
    resolveTest(response)
    await flushPromises()
    expect(useMessage().messages.value[0]).toMatchObject({
      type: 'success',
      text: '元仓主账号 测试成功 · 2026/11/30 10:06:00',
    })
    expect(testing.attributes('title')).toBe('测试连接')
    expect(view.get('section[aria-label="元仓主账号的开放平台 API"] time').attributes('datetime'))
      .toBe(response.data.tested_at)
    expect(view.find('section[aria-label="元仓主账号的网页采集"] time').exists()).toBe(false)
    view.unmount()
  })

  it('停用连接不发请求，重测失败会用后端提示替换成功时间', async () => {
    testConnection
      .mockResolvedValueOnce({
        code: 200,
        message: '连接测试成功。',
        data: { status: 'success', tested_at: '2026-11-30T10:06:00+08:00' },
      })
      .mockRejectedValueOnce(
        new axios.AxiosError('测试失败', undefined, undefined, undefined, {
          data: { errors: { code: 'yc_timeout', message: '请求元仓超时，请稍后重试。' } },
        } as import('axios').AxiosResponse),
      )
    const view = mountView()
    await flushPromises()
    const disabledTest = getApiTest(view, '元仓停用账号')
    expect(disabledTest.attributes('disabled')).toBeDefined()
    await disabledTest.trigger('click')
    expect(testConnection).not.toHaveBeenCalled()

    const testing = getApiTest(view, '元仓主账号')
    await testing.trigger('click')
    await flushPromises()
    expect(useMessage().messages.value[0]?.type).toBe('success')
    await testing.trigger('click')
    await flushPromises()
    expect(useMessage().messages.value[0]).toMatchObject({
      type: 'error',
      text: '元仓主账号 测试失败：请求元仓超时，请稍后重试。',
    })
    expect(view.find('section[aria-label="元仓主账号的开放平台 API"] time').exists()).toBe(false)
    view.unmount()
  })
})

describe('删除海外仓连接', () => {
  beforeEach(() => {
    getList.mockReset().mockResolvedValue(listResponse('元仓主账号'))
    deleteConnection.mockReset()
    hasPermission.mockImplementation((code) => code === 'overseas_warehouse.manage_connections')
  })

  /** 从指定连接的快捷菜单打开删除确认。 */
  async function openDeleteDialog(view: ReturnType<typeof mountView>, name = '元仓主账号') {
    const menu = await openConnectionActions(view, name)
    const option = menu.findAll('[role="option"]').find((item) => item.text() === '删除连接')
    if (!option) throw new Error('找不到删除连接选项')
    await option.trigger('click')
  }

  /** 点击公共确认弹窗中的指定按钮。 */
  async function clickDeleteDialogButton(view: ReturnType<typeof mountView>, label: string) {
    const button = view.findAll('button').find((item) => item.text() === label)
    if (!button) throw new Error(`找不到确认弹窗按钮：${label}`)
    await button.trigger('click')
  }

  it('只读账号无法看到删除入口', async () => {
    hasPermission.mockImplementation((code) => code === 'overseas_warehouse.view')
    const view = mountView()
    await flushPromises()
    expect(view.get('li').text()).toContain('元仓主账号')
    expect(view.find('button[aria-label^="连接快捷操作"]').exists()).toBe(false)
    expect(view.text()).not.toContain('删除连接')
    expect(deleteConnection).not.toHaveBeenCalled()
    view.unmount()
  })

  it('取消确认时保留连接且不发删除请求', async () => {
    const view = mountView()
    await flushPromises()
    await openDeleteDialog(view)
    expect(view.text()).toContain('确认删除这条连接？')
    expect(deleteConnection).not.toHaveBeenCalled()
    await clickDeleteDialogButton(view, '取消')
    expect(view.text()).not.toContain('确认删除这条连接？')
    expect(view.get('li').text()).toContain('元仓主账号')
    expect(deleteConnection).not.toHaveBeenCalled()
    view.unmount()
  })

  it('确认删除后刷新列表，删除末页唯一记录时回到上一页', async () => {
    getList
      .mockResolvedValueOnce(listResponse('元仓主账号'))
      .mockResolvedValueOnce(listResponse('元仓末页连接', 2))
      .mockResolvedValueOnce(listResponse('元仓主账号'))
    deleteConnection.mockResolvedValueOnce({
      code: 200,
      message: '海外仓连接已删除。',
      data: { deleted_connection_id: 2 },
    })
    const view = mountView()
    await flushPromises()
    await view.get('button[aria-label="下一页"]').trigger('click')
    await flushPromises()
    await openDeleteDialog(view, '元仓末页连接')
    expect(view.text()).toContain('元仓末页连接')
    await clickDeleteDialogButton(view, '确认删除')
    await flushPromises()
    expect(deleteConnection).toHaveBeenCalledExactlyOnceWith(2)
    expect(getList).toHaveBeenCalledTimes(3)
    expect(getList).toHaveBeenLastCalledWith({ page: 1, page_size: 20 })
    expect(view.get('li').text()).toContain('元仓主账号')
    expect(view.text()).not.toContain('元仓末页连接')
    view.unmount()
  })

  it('409 显示后端占用提示，并保留当前列表中的连接', async () => {
    const reason = '这条连接仍被使用，请先更换连接或解除绑定。'
    deleteConnection.mockRejectedValueOnce(
      new axios.AxiosError('删除失败', undefined, undefined, undefined, {
        status: 409,
        data: { errors: { code: 'connection_in_use', message: reason } },
      } as import('axios').AxiosResponse),
    )
    const view = mountView()
    await flushPromises()
    await openDeleteDialog(view)
    await clickDeleteDialogButton(view, '确认删除')
    await flushPromises()
    expect(deleteConnection).toHaveBeenCalledExactlyOnceWith(1)
    expect(useMessage().messages.value[0]).toMatchObject({ type: 'warning', text: reason })
    expect(getList).toHaveBeenCalledTimes(1)
    expect(view.get('li').text()).toContain('元仓主账号')
    view.unmount()
  })
})

describe('新增海外仓连接', () => {
  beforeEach(() => {
    getList.mockReset().mockResolvedValue(listResponse(''))
    createConnection.mockReset()
    hasPermission.mockImplementation((code) => code === 'overseas_warehouse.manage_connections')
  })

  it('凭据遮挡显示，缺少任一项时不会提交', async () => {
    const view = mountView()
    await view.get('.connection-tools button').trigger('click')
    const key = view.get('#warehouse-connection-app_key')
    const secret = view.get('#warehouse-connection-app_secret')
    expect(key.attributes('type')).toBe('password')
    expect(secret.attributes('type')).toBe('password')
    expect(view.text()).toContain('元仓')
    await view.get('#warehouse-connection-name').setValue('元仓验收账号')
    await key.setValue('fake-key')
    Object.assign(secret.element, { scrollIntoView: () => undefined })
    await view.get('form').trigger('submit')
    await flushPromises()
    expect(view.text()).toContain('请填写 App Secret。')
    expect(createConnection).not.toHaveBeenCalled()
    view.unmount()
  })

  it('确认放弃后关闭表单，再打开时凭据为空', async () => {
    const view = mountView()
    await view.get('.connection-tools button').trigger('click')
    await view.get('#warehouse-connection-app_key').setValue('fake-key')
    const cancel = view.findAll('button').find((button) => button.text() === '取消')
    expect(cancel).toBeDefined()
    await cancel?.trigger('click')
    expect(view.text()).toContain('确定关闭连接表单？')
    const discard = view.findAll('button').find((button) => button.text() === '放弃新增')
    expect(discard).toBeDefined()
    await discard?.trigger('click')
    expect(view.find('form').exists()).toBe(false)
    await view.get('.connection-tools button').trigger('click')
    expect(view.get<HTMLInputElement>('#warehouse-connection-app_key').element.value).toBe('')
    expect(createConnection).not.toHaveBeenCalled()
    view.unmount()
  })

  it('后端字段报错后可重新保存，成功后刷新并清空凭据', async () => {
    const refreshed = listResponse('元仓验收账号')
    createConnection.mockRejectedValueOnce(
      new axios.AxiosError('保存失败', undefined, undefined, undefined, {
        data: { errors: { name: ['连接名称已存在。'] } },
      } as import('axios').AxiosResponse),
    )
    createConnection.mockResolvedValueOnce({
      code: 201,
      message: '海外仓连接已创建。',
      data: refreshed.data.results[0]!,
    })
    getList.mockResolvedValueOnce(listResponse('')).mockResolvedValueOnce(refreshed)
    const view = mountView()
    await view.get('.connection-tools button').trigger('click')
    const name = view.get('#warehouse-connection-name')
    Object.assign(name.element, { scrollIntoView: () => undefined })
    await name.setValue('元仓重复名称')
    await view.get('#warehouse-connection-app_key').setValue(' fake-key ')
    await view.get('#warehouse-connection-app_secret').setValue('fake-secret')
    await view.get('form').trigger('submit')
    await flushPromises()
    expect(view.text()).toContain('连接名称已存在。')
    expect(getList).toHaveBeenCalledTimes(1)

    await name.setValue(' 元仓验收账号 ')
    await view.get('form').trigger('submit')
    await flushPromises()
    expect(createConnection).toHaveBeenLastCalledWith({
      name: '元仓验收账号',
      provider_code: 'yc',
      app_key: ' fake-key ',
      app_secret: 'fake-secret',
      is_active: true,
    })
    expect(view.find('form').exists()).toBe(false)
    expect(getList).toHaveBeenCalledTimes(2)
    expect(view.get('[aria-label="海外仓连接统计"] dd').text()).toBe('21')
    expect(view.get('li').text()).toContain('元仓验收账号')
    await view.get('.connection-tools button').trigger('click')
    for (const input of view.findAll<HTMLInputElement>('input[type="password"]')) {
      expect(input.element.value).toBe('')
    }
    view.unmount()
  })
})
