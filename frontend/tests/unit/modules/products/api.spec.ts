import { beforeEach, describe, expect, it, vi } from 'vitest'

const requestMock = vi.hoisted(() => ({
  delete: vi.fn<(url: string) => Promise<{ data: unknown }>>(),
  patch: vi.fn<(url: string, payload: unknown) => Promise<{ data: unknown }>>(),
  post: vi.fn<(url: string, payload: unknown) => Promise<{ data: unknown }>>(),
}))

vi.mock('@/api/request', () => ({
  default: requestMock,
}))

import {
  deleteProduct,
  deleteProductsBatch,
  updateProductCategoriesBatch,
  updateProductStatusBatch,
  updateProductTagsBatch,
} from '@/modules/products/api'

describe('product operation api', () => {
  beforeEach(() => {
    requestMock.delete.mockReset()
    requestMock.patch.mockReset()
    requestMock.post.mockReset()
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

  it('使用批量删除动作地址发送商品编号', async () => {
    const payload = { product_ids: [18, 21] }
    const response = {
      code: 200,
      message: '商品批量删除操作完成。',
      data: {
        batch_id: '12ddca4d-d901-4e18-a906-d823c30e3c49',
        requested_count: 2,
        success_count: 1,
        failed_count: 1,
        results: [],
      },
    }
    requestMock.post.mockResolvedValue({ data: response })

    await expect(deleteProductsBatch(payload)).resolves.toEqual(response)
    expect(requestMock.post).toHaveBeenCalledWith('/products/batch/delete/', payload)
  })

  it('使用批量分类地址发送添加关系载荷', async () => {
    const payload = {
      product_ids: [18, 21],
      operation: 'add' as const,
      category_ids: [3, 5],
    }
    const response = {
      code: 200,
      message: '商品批量分类操作完成。',
      data: {
        batch_id: '12ddca4d-d901-4e18-a906-d823c30e3c49',
        operation: 'add',
        category_ids: [3, 5],
        requested_count: 2,
        success_count: 2,
        failed_count: 0,
        results: [],
      },
    }
    requestMock.patch.mockResolvedValue({ data: response })

    await expect(updateProductCategoriesBatch(payload)).resolves.toEqual(response)
    expect(requestMock.patch).toHaveBeenCalledWith('/products/batch/categories/', payload)
  })

  it('使用批量标签地址发送移除关系载荷', async () => {
    const payload = {
      product_ids: [18, 21],
      operation: 'remove' as const,
      tag_ids: [7],
    }
    const response = {
      code: 200,
      message: '商品批量标签操作完成。',
      data: {
        batch_id: '12ddca4d-d901-4e18-a906-d823c30e3c49',
        operation: 'remove',
        tag_ids: [7],
        requested_count: 2,
        success_count: 2,
        failed_count: 0,
        results: [],
      },
    }
    requestMock.patch.mockResolvedValue({ data: response })

    await expect(updateProductTagsBatch(payload)).resolves.toEqual(response)
    expect(requestMock.patch).toHaveBeenCalledWith('/products/batch/tags/', payload)
  })
})
