import { beforeEach, describe, expect, it, vi } from 'vitest'

import { getApiErrorMessage } from '@/api/error'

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
  delete: vi.fn<(url: string) => Promise<{ data: unknown }>>(),
}))

vi.mock('@/api/request', () => ({ default: requestMock }))

import {
  createInventorySummaryDataset,
  exportInventoryStock,
  getInventoryErpProductDetail,
  getInventoryLiveStock,
  getInventoryStock,
  refreshInventoryStock,
  updateInventoryRefreshSchedule,
} from '@/modules/inventory/api'

describe('inventory api', () => {
  beforeEach(() => {
    requestMock.get.mockReset()
    requestMock.post.mockReset()
    requestMock.patch.mockReset()
    requestMock.delete.mockReset()
  })

  it('按固定快照和低库存条件查询单仓明细', async () => {
    const response = { code: 200, message: '获取列表成功。', data: { count: 0, results: [] } }
    requestMock.get.mockResolvedValue({ data: response })

    await expect(
      getInventoryStock(2, {
        snapshot_id: 5,
        keyword: 'SET',
        availability: 'low',
        low_stock_threshold: '10',
        page: 2,
        page_size: 50,
      }),
    ).resolves.toEqual(response)

    expect(requestMock.get).toHaveBeenCalledWith('/inventory/stock-sources/2/stock/', {
      params: {
        snapshot_id: 5,
        keyword: 'SET',
        availability: 'low',
        low_stock_threshold: '10',
        page: 2,
        page_size: 50,
      },
    })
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

  it('使用无请求体的单仓刷新接口', async () => {
    const response = { code: 200, message: '库存刷新成功。', data: { is_stale: false } }
    requestMock.post.mockResolvedValue({ data: response, headers: {} })

    await expect(refreshInventoryStock(2)).resolves.toEqual(response)
    expect(requestMock.post).toHaveBeenCalledWith('/inventory/stock-sources/2/refresh/')
  })

  it('创建固定跨仓汇总数据集', async () => {
    const filters = {
      keyword: 'SET',
      availability_status: 'low_stock' as const,
      low_stock_threshold: '10',
    }
    const response = {
      code: 201,
      message: '跨仓汇总数据集已生成。',
      data: { dataset_id: 'dataset-1' },
    }
    requestMock.post.mockResolvedValue({ data: response, headers: {} })

    await expect(createInventorySummaryDataset(filters)).resolves.toEqual(response)
    expect(requestMock.post).toHaveBeenCalledWith('/inventory/stock-summary/datasets/', filters)
  })

  it('保存仓库自动刷新计划', async () => {
    const payload = { is_enabled: true, interval_minutes: 60 }
    const response = { code: 200, message: '库存刷新计划已保存。', data: { source_id: 2 } }
    requestMock.patch.mockResolvedValue({ data: response })

    await expect(updateInventoryRefreshSchedule(2, payload)).resolves.toEqual(response)
    expect(requestMock.patch).toHaveBeenCalledWith(
      '/inventory/stock-source-settings/2/refresh-schedule/',
      payload,
    )
  })

  it('按固定快照、选中记录和自选列导出单仓 Excel', async () => {
    const blob = new Blob(['inventory'])
    const payload = {
      snapshot_id: 5,
      record_ids: [53, 54],
      fields: ['external_sku', 'available'] as const,
    }
    requestMock.post.mockResolvedValue({
      data: blob,
      headers: {
        'content-type': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        'content-disposition': 'attachment; filename="inventory-stock-2-5.xlsx"',
      },
    })

    await expect(
      exportInventoryStock(2, { ...payload, fields: [...payload.fields] }),
    ).resolves.toEqual({
      blob,
      filename: 'inventory-stock-2-5.xlsx',
    })
    expect(requestMock.post).toHaveBeenCalledWith(
      '/inventory/stock-sources/2/stock/export/',
      { ...payload, fields: [...payload.fields] },
      { responseType: 'blob' },
    )
  })

  it('还原 Excel Blob 错误以复用全局错误文案', async () => {
    const error = {
      isAxiosError: true,
      response: {
        status: 403,
        data: new Blob([
          JSON.stringify({
            code: 403,
            message: '无权导出库存。',
            errors: { code: 'permission_denied' },
          }),
        ]),
      },
    }
    requestMock.post.mockRejectedValue(error)

    await expect(
      exportInventoryStock(2, { snapshot_id: 5, fields: ['external_sku'] }),
    ).rejects.toBe(error)
    expect(getApiErrorMessage(error)).toBe('无权导出库存。')
  })
})
