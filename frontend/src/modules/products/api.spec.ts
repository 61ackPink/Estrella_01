import { beforeEach, describe, expect, it, vi } from 'vitest'

const requestMock = vi.hoisted(() => ({
  delete: vi.fn<(url: string) => Promise<{ data: unknown }>>(),
  patch: vi.fn<(url: string, payload: unknown) => Promise<{ data: unknown }>>(),
}))

vi.mock('@/api/request', () => ({
  default: requestMock,
}))

import { deleteProduct, updateProductStatusBatch } from '@/modules/products/api'

describe('deleteProduct', () => {
  beforeEach(() => {
    requestMock.delete.mockReset()
    requestMock.patch.mockReset()
  })

  it('使用商品详情地址发送 DELETE 并返回统一响应', async () => {
    const response = {
      code: 200,
      message: '商品删除成功。',
      data: { deleted_product_id: 18 },
    }
    requestMock.delete.mockResolvedValue({ data: response })

    await expect(deleteProduct(18)).resolves.toEqual(response)
    expect(requestMock.delete).toHaveBeenCalledWith('/products/18/')
  })

  it('使用批量状态地址发送商品编号和目标状态', async () => {
    const payload = { product_ids: [18, 21], status: 'disabled' as const }
    const response = {
      code: 200,
      message: '商品批量状态操作完成。',
      data: {
        batch_id: '12ddca4d-d901-4e18-a906-d823c30e3c49',
        target_status: 'disabled',
        requested_count: 2,
        success_count: 2,
        failed_count: 0,
        results: [],
      },
    }
    requestMock.patch.mockResolvedValue({ data: response })

    await expect(updateProductStatusBatch(payload)).resolves.toEqual(response)
    expect(requestMock.patch).toHaveBeenCalledWith('/products/batch/status/', payload)
  })
})
