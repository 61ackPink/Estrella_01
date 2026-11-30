// 这个文件负责：用模拟接口检查海外仓连接列表的状态、分页和刷新。

import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { getOverseasWarehouseConnectionList } from '@/modules/overseas-warehouse/api'
import type { OverseasWarehouseConnectionListData } from '@/modules/overseas-warehouse/types'
import { pageComponentRegistry } from '@/router/pageComponents'
import OverseasWarehouseConfigurationView from '@/views/overseas-warehouse/OverseasWarehouseConfigurationView.vue'

vi.mock('@/modules/overseas-warehouse/api', () => ({
  getOverseasWarehouseConnectionList: vi.fn<typeof getOverseasWarehouseConnectionList>(),
}))
const getList = vi.mocked(getOverseasWarehouseConnectionList)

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

/** 保留真实列表和分页组件，只替换依赖浏览器断点监听的工具栏外壳。 */
function mountView() {
  return mount(OverseasWarehouseConfigurationView, {
    global: {
      stubs: { AppResponsiveFilterBar: { template: '<div><slot name="tools" /></div>' } },
    },
  })
}

describe('海外仓连接只读列表', () => {
  beforeEach(() => {
    getList.mockReset()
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
