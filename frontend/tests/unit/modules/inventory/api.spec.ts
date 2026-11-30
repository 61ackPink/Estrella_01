import { beforeEach, describe, expect, it, vi } from 'vitest'

const requestMock = vi.hoisted(() => ({
  get: vi.fn<
    (url: string, config?: unknown) => Promise<{ data: unknown; headers?: Record<string, string> }>
  >(),
  post: vi.fn<
    (
      url: string,
      payload?: unknown,
      config?: unknown,
    ) => Promise<{ data: unknown; headers: Record<string, string> }>
  >(),
  patch: vi.fn<(url: string, payload: unknown) => Promise<{ data: unknown }>>(),
}))

vi.mock('@/api/request', () => ({ default: requestMock }))

import { getApiErrorMessage } from '@/api/error'
import {
  exportInventoryStockPage,
  getInventoryErpProductDetail,
  testInventoryConnection,
  createInventoryStockSource,
  updateInventoryStockSource,
  getInventoryLiveStock,
} from '@/modules/inventory/api'

describe('inventory api', () => {
  beforeEach(() => {
    requestMock.get.mockReset()
    requestMock.post.mockReset()
    requestMock.patch.mockReset()
  })

  it('实时库存和 ERP 详情分别传入仓库来源和精确 SKU', async () => {
    requestMock.get.mockResolvedValue({ data: { code: 200, message: '', data: {} } })
    const { signal } = new AbortController()

    await getInventoryLiveStock(2, { external_sku: undefined, page: 1, page_size: 20 }, signal)
    await getInventoryLiveStock(2, { external_sku: 'Item+001', page: 2, page_size: 20 }, signal)
    await getInventoryErpProductDetail(2, 'Item+001', signal)

    expect(requestMock.get).toHaveBeenNthCalledWith(1, '/inventory/stock/', {
      params: { source_id: 2, page: 1, page_size: 20 },
      signal,
      timeout: 65_000,
    })
    expect(requestMock.get).toHaveBeenNthCalledWith(2, '/inventory/stock/', {
      params: { source_id: 2, external_sku: 'Item+001', page: 2, page_size: 20 },
      signal,
      timeout: 65_000,
    })
    expect(requestMock.get).toHaveBeenNthCalledWith(3, '/inventory/products/detail/', {
      params: { source_id: 2, external_sku: 'Item+001' },
      signal,
      timeout: 95_000,
    })
  })

  it('管理员测试连接沿用不带请求体的接口', async () => {
    const response = { code: 200, message: '', data: { warehouse_count: 1 } }
    requestMock.post.mockResolvedValue({ data: response, headers: {} })

    await expect(testInventoryConnection(2)).resolves.toEqual(response)
    expect(requestMock.post).toHaveBeenCalledWith('/inventory/connections/2/test/')
  })

  it('当前页导出使用 JSON 请求并读取下载文件名，缺省时使用固定名称', async () => {
    const blob = new Blob(['workbook'])
    const { signal } = new AbortController()
    requestMock.post
      .mockResolvedValueOnce({
        data: blob,
        headers: { 'content-disposition': "attachment; filename*=UTF-8''%E5%BA%93%E5%AD%98.xlsx" },
      })
      .mockResolvedValueOnce({ data: blob, headers: {} })

    await expect(
      exportInventoryStockPage(2, { page: 2, page_size: 10, external_sku: '001+A' }, signal),
    ).resolves.toEqual({ blob, filename: '库存.xlsx' })
    expect(requestMock.post).toHaveBeenNthCalledWith(
      1,
      '/inventory/stock/export/',
      { source_id: 2, page: 2, page_size: 10, external_sku: '001+A' },
      { responseType: 'blob', signal, timeout: 65_000 },
    )
    await expect(exportInventoryStockPage(2, { page: 1, page_size: 20 })).resolves.toEqual({
      blob,
      filename: 'inventory-stock.xlsx',
    })
    expect(requestMock.post.mock.lastCall?.[1]).toEqual({ source_id: 2, page: 1, page_size: 20 })
  })

  it('将 Excel 请求的 Blob 错误恢复为后端 JSON 消息', async () => {
    const message = '元仓接口请求超时。'
    const data = new Blob([JSON.stringify({ errors: { code: 'erp_timeout' }, message })])
    const error = { isAxiosError: true, response: { status: 504, data } }
    requestMock.post.mockRejectedValueOnce(error)

    await expect(exportInventoryStockPage(2, { page: 1, page_size: 20 })).rejects.toBe(error)
    expect(getApiErrorMessage(error)).toBe(message)
  })

  it('仓库登记和站点绑定分别使用配置接口', async () => {
    const binding = { site_id: 2, external_site_code: 'TH' }
    const source = { ...binding, connection_id: 2, warehouse_code: '055' }
    const response = { code: 200, message: '', data: { ...source, id: 2 } }
    requestMock.post.mockResolvedValue({ data: response, headers: {} })
    requestMock.patch.mockResolvedValue({ data: response })

    await expect(createInventoryStockSource(source)).resolves.toEqual(response)
    await expect(updateInventoryStockSource(2, binding)).resolves.toEqual(response)
    expect(requestMock.post).toHaveBeenCalledWith('/inventory/stock-source-settings/', source)
    expect(requestMock.patch).toHaveBeenCalledWith('/inventory/stock-source-settings/2/', binding)
  })
})
