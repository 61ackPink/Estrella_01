import { beforeEach, describe, expect, it, vi } from 'vitest'

const requestMock = vi.hoisted(() => ({
  delete: vi.fn<(url: string) => Promise<{ data: unknown }>>(),
}))

vi.mock('@/api/request', () => ({
  default: requestMock,
}))

import { deleteProduct } from '@/modules/products/api'

describe('deleteProduct', () => {
  beforeEach(() => {
    requestMock.delete.mockReset()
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
})
