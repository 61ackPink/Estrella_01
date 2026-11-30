// 这个文件负责：用模拟接口检查海外仓连接列表和新增表单。

import { flushPromises, mount } from '@vue/test-utils'
import axios from 'axios'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import {
  createOverseasWarehouseConnection,
  getOverseasWarehouseConnectionList,
} from '@/modules/overseas-warehouse/api'
import type { OverseasWarehouseConnectionListData } from '@/modules/overseas-warehouse/types'
import { pageComponentRegistry } from '@/router/pageComponents'
import OverseasWarehouseConfigurationView from '@/views/overseas-warehouse/OverseasWarehouseConfigurationView.vue'

vi.mock('@/modules/overseas-warehouse/api', () => ({
  getOverseasWarehouseConnectionList: vi.fn<typeof getOverseasWarehouseConnectionList>(),
  createOverseasWarehouseConnection: vi.fn<typeof createOverseasWarehouseConnection>(),
}))
const hasPermission = vi.hoisted(() => vi.fn<(code: string) => boolean>())
vi.mock('@/stores/permission', () => ({ usePermissionStore: () => ({ hasPermission }) }))
const getList = vi.mocked(getOverseasWarehouseConnectionList)
const createConnection = vi.mocked(createOverseasWarehouseConnection)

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
        AppResponsiveFilterBar: { template: '<div><slot name="tools" /></div>' },
        AppModal: {
          props: ['modelValue', 'suspended'],
          template:
            '<div v-if="modelValue" v-show="!suspended"><slot /><slot name="footer" /></div>',
        },
      },
    },
  })
}

describe('海外仓连接只读列表', () => {
  beforeEach(() => {
    getList.mockReset()
    hasPermission.mockReset().mockReturnValue(false)
  })

  it('用查看权限登记动态组件', async () => {
    const definition = pageComponentRegistry['overseas-warehouse-configuration']!
    expect(definition.permissionCode).toBe('overseas_warehouse.view')
    expect(await definition.component()).toHaveProperty(
      'default',
      OverseasWarehouseConfigurationView,
    )
  })

  it('首次加载后展示连接名称、服务商和两类状态', async () => {
    getList.mockResolvedValueOnce(listResponse('元仓主账号'))
    const view = mountView()
    expect(view.text()).toContain('正在加载海外仓连接')
    await flushPromises()
    expect(view.text()).not.toContain('新增连接')
    expect(getList).toHaveBeenCalledWith({ page: 1, page_size: 20 })
    for (const field of ['元仓主账号', '元仓', '已启用', '已配置']) {
      expect(view.get('li').text()).toContain(field)
    }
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
    expect(view.get('li').text()).toContain('元仓验收账号')
    await view.get('.connection-tools button').trigger('click')
    for (const input of view.findAll<HTMLInputElement>('input[type="password"]')) {
      expect(input.element.value).toBe('')
    }
    view.unmount()
  })
})
