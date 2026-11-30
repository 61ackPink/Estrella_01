// 这个文件负责：确认海外仓连接请求使用正确的地址、参数和请求体。

import { beforeEach, describe, expect, it, vi } from 'vitest'

const requestMock = vi.hoisted(() => ({
  get: vi.fn<(url: string, config?: unknown) => Promise<{ data: unknown }>>(),
  patch: vi.fn<(url: string, payload: unknown) => Promise<{ data: unknown }>>(),
  post: vi.fn<(url: string, payload?: unknown) => Promise<{ data: unknown }>>(),
  delete: vi.fn<(url: string) => Promise<{ data: unknown }>>(),
}))

vi.mock('@/api/request', () => ({
  default: requestMock,
}))

import {
  createOverseasWarehouseConnection,
  deleteOverseasWarehouseConnection,
  getOverseasWarehouseConnectionList,
  testOverseasWarehouseConnection,
  updateOverseasWarehouseConnection,
} from '@/modules/overseas-warehouse/api'

describe('overseas warehouse connection api', () => {
  beforeEach(() => {
    requestMock.get.mockReset()
    requestMock.patch.mockReset()
    requestMock.post.mockReset()
    requestMock.delete.mockReset()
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
