// 这个文件负责：确认海外仓连接请求使用正确的地址、参数和请求体。

import { beforeEach, describe, expect, it, vi } from 'vitest'

const requestMock = vi.hoisted(() => ({
  get: vi.fn<(url: string, config?: unknown) => Promise<{ data: unknown }>>(),
  patch: vi.fn<(url: string, payload: unknown) => Promise<{ data: unknown }>>(),
  put: vi.fn<(url: string, payload: unknown) => Promise<{ data: unknown }>>(),
  post: vi.fn<(url: string, payload?: unknown, config?: unknown) => Promise<{ data: unknown }>>(),
  delete: vi.fn<(url: string) => Promise<{ data: unknown }>>(),
}))

vi.mock('@/api/request', () => ({
  default: requestMock,
}))

import {
  createOverseasWarehouseConnection,
  deleteOverseasWarehouseConnection,
  getAvailableWarehouses,
  getConnectionInventoryDefaults,
  getOverseasWarehouseConnectionDetail,
  getOverseasWarehouseConnectionList,
  saveConnectionWebAccount,
  syncConnectionBundles,
  syncConnectionWarehouses,
  testConnectionWebAccount,
  testOverseasWarehouseConnection,
  updateOverseasWarehouseConnection,
  updateWarehouseStatus,
  updateConnectionInventoryDefaults,
} from '@/modules/overseas-warehouse/api'

describe('overseas warehouse connection api', () => {
  beforeEach(() => {
    requestMock.get.mockReset()
    requestMock.patch.mockReset()
    requestMock.put.mockReset()
    requestMock.post.mockReset()
    requestMock.delete.mockReset()
  })

  it('网页账号用 PUT 提交完整凭据，登录测试用无请求体的 POST', async () => {
    requestMock.put.mockResolvedValueOnce({ data: { code: 200 } })
    requestMock.post.mockResolvedValueOnce({ data: { code: 200 } })
    const path = '/overseas-warehouse/connections/9/web-account/'
    const credentials = { username: 'example', password: ' fake-password ' }
    await saveConnectionWebAccount(9, credentials)
    await testConnectionWebAccount(9)
    expect(requestMock.put).toHaveBeenCalledExactlyOnceWith(path, credentials)
    expect(requestMock.post).toHaveBeenCalledExactlyOnceWith(path + 'test/')
  })

  it('按连接读取和保存默认仓库，提交带前导零的编码', async () => {
    requestMock.get.mockResolvedValue({ data: { code: 200 } })
    requestMock.patch.mockResolvedValue({ data: { code: 200 } })
    const connectionPath = '/overseas-warehouse/connections/9/inventory-defaults/'
    const defaults = { default_site_code: 'TH', default_warehouse_code: '008' }

    await getConnectionInventoryDefaults(9)
    await updateConnectionInventoryDefaults(9, defaults)

    expect(requestMock.get).toHaveBeenCalledExactlyOnceWith(connectionPath)
    expect(requestMock.patch).toHaveBeenCalledExactlyOnceWith(connectionPath, defaults)
  })

  it('同步组合按连接编号发送空请求体，并返回四项统计', async () => {
    const response = {
      code: 200,
      data: { count: 33, created_count: 0, updated_count: 0, unchanged_count: 33 },
    }
    requestMock.post.mockResolvedValueOnce({ data: response })

    await expect(syncConnectionBundles(9)).resolves.toEqual(response)
    expect(requestMock.post).toHaveBeenCalledExactlyOnceWith(
      '/overseas-warehouse/connections/9/bundles/sync/',
      undefined,
      { timeout: 120_000 },
    )
  })

  it('查看账号仓库只发送指定连接的 GET，并保留编码原文', async () => {
    const response = {
      code: 200,
      data: {
        synced_at: '2026-12-01T15:00:00+08:00',
        warehouses: [
          { warehouse_code: '055', name: 'YCTH-FULIN', site_code: 'TH', is_active: true },
        ],
      },
    }
    requestMock.get.mockResolvedValue({ data: response })
    await expect(getAvailableWarehouses(9)).resolves.toEqual(response)
    expect(requestMock.get).toHaveBeenCalledExactlyOnceWith(
      '/overseas-warehouse/connections/9/warehouses/',
    )
    expect(requestMock.post).not.toHaveBeenCalled()
  })

  it('同步仓库时只发送带连接编号的 POST，不携带请求体', async () => {
    const response = {
      code: 200,
      data: { synced_at: '2026-12-01T15:00:00+08:00', warehouse_count: 1 },
    }
    requestMock.post.mockResolvedValue({ data: response })

    await expect(syncConnectionWarehouses(9)).resolves.toEqual(response)
    expect(requestMock.post).toHaveBeenCalledExactlyOnceWith(
      '/overseas-warehouse/connections/9/warehouses/sync/',
    )
  })

  it('按连接保存仓库状态，PATCH 请求保留编码前导零', async () => {
    const payload = { warehouse_code: '008', is_active: false }
    const response = { code: 200, data: payload }
    requestMock.patch.mockResolvedValueOnce({ data: response })

    await expect(updateWarehouseStatus(9, payload)).resolves.toEqual(response)
    expect(requestMock.patch).toHaveBeenCalledExactlyOnceWith(
      '/overseas-warehouse/connections/9/warehouses/status/',
      payload,
    )
  })

  it('分页读取海外仓连接普通信息', async () => {
    const params = { page: 2, page_size: 20 }
    const response = {
      code: 200,
      message: '获取列表成功。',
      data: {
        count: 1,
        page: 2,
        page_size: 20,
        total_pages: 2,
        results: [],
      },
    }
    requestMock.get.mockResolvedValue({ data: response })

    await expect(getOverseasWarehouseConnectionList(params)).resolves.toEqual(response)
    expect(requestMock.get).toHaveBeenCalledWith('/overseas-warehouse/connections/', { params })
  })

  it('按连接编号读取详情，不发送请求体', async () => {
    const response = { code: 200, data: { id: 9, name: '元仓主账号' } }
    requestMock.get.mockResolvedValue({ data: response })

    await expect(getOverseasWarehouseConnectionDetail(9)).resolves.toEqual(response)
    expect(requestMock.get).toHaveBeenCalledExactlyOnceWith('/overseas-warehouse/connections/9/')
  })

  it('新建连接时提交服务商和完整凭据', async () => {
    const payload = {
      name: '元仓主账号',
      provider_code: 'yc' as const,
      app_key: 'example-app-key',
      app_secret: 'example-app-secret',
      is_active: true,
    }
    const response = {
      code: 201,
      message: '海外仓连接已创建。',
      data: { id: 1 },
    }
    requestMock.post.mockResolvedValue({ data: response })

    await expect(createOverseasWarehouseConnection(payload)).resolves.toEqual(response)
    expect(requestMock.post).toHaveBeenCalledWith('/overseas-warehouse/connections/', payload)
  })

  it('编辑普通信息时允许不提交凭据字段', async () => {
    const payload = { name: '元仓备用账号', is_active: false }
    const response = {
      code: 200,
      message: '海外仓连接已修改。',
      data: { id: 1 },
    }
    requestMock.patch.mockResolvedValue({ data: response })

    await expect(updateOverseasWarehouseConnection(1, payload)).resolves.toEqual(response)
    expect(requestMock.patch).toHaveBeenCalledWith('/overseas-warehouse/connections/1/', payload)
  })

  it('删除连接时只发送带编号的地址，不携带请求体', async () => {
    const response = {
      code: 200,
      message: '海外仓连接已删除。',
      data: { deleted_connection_id: 1 },
    }
    requestMock.delete.mockResolvedValue({ data: response })

    await expect(deleteOverseasWarehouseConnection(1)).resolves.toEqual(response)
    expect(requestMock.delete).toHaveBeenCalledExactlyOnceWith('/overseas-warehouse/connections/1/')
  })

  it('测试连接时只发送地址，不携带请求体', async () => {
    const response = {
      code: 200,
      message: '连接测试成功。',
      data: {
        status: 'success' as const,
        tested_at: '2026-11-30T10:06:00+08:00',
      },
    }
    requestMock.post.mockResolvedValue({ data: response })

    await expect(testOverseasWarehouseConnection(1)).resolves.toEqual(response)
    expect(requestMock.post).toHaveBeenCalledWith('/overseas-warehouse/connections/1/test/')
  })
})
