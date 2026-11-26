import { beforeEach, describe, expect, it, vi } from 'vitest'

const requestMock = vi.hoisted(() => ({
  get: vi.fn<(url: string, config?: unknown) => Promise<{
    data: unknown
    headers?: Record<string, string>
  }>>(),
  delete: vi.fn<(url: string) => Promise<{ data: unknown }>>(),
  patch: vi.fn<(url: string, payload: unknown) => Promise<{ data: unknown }>>(),
  post: vi.fn<(url: string, payload?: unknown, config?: unknown) => Promise<{
    data: unknown
    headers?: Record<string, string>
  }>>(),
}))

vi.mock('@/api/request', () => ({
  default: requestMock,
}))

import {
  createProductAttachment,
  downloadProductExcelTemplate,
  exportProductExcel,
  deleteProductAttachment,
  deleteProduct,
  deleteProductsBatch,
  getProductAttachmentList,
  getProductSensitiveInfo,
  importProductExcel,
  previewProductExcel,
  updateProductAttachment,
  updateProductCategoriesBatch,
  updateProductSensitiveInfo,
  updateProductStatusBatch,
  updateProductTagsBatch,
} from '@/modules/products/api'

describe('product operation api', () => {
  beforeEach(() => {
    requestMock.get.mockReset()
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

  it('通过独立权限地址读取商品敏感资料', async () => {
    const response = {
      code: 200,
      message: '获取商品敏感资料成功。',
      data: { product_id: 18, purchase_cost: '12.5000', purchase_currency: 'CNY' },
    }
    requestMock.get.mockResolvedValue({ data: response })

    await expect(getProductSensitiveInfo(18)).resolves.toEqual(response)
    expect(requestMock.get).toHaveBeenCalledWith('/products/18/sensitive-info/')
  })

  it('通过独立权限地址修改商品敏感资料', async () => {
    const payload = { purchase_cost: '12.5000', purchase_currency: 'CNY' }
    const response = {
      code: 200,
      message: '商品敏感资料修改成功。',
      data: { product_id: 18, ...payload },
    }
    requestMock.patch.mockResolvedValue({ data: response })

    await expect(updateProductSensitiveInfo(18, payload)).resolves.toEqual(response)
    expect(requestMock.patch).toHaveBeenCalledWith('/products/18/sensitive-info/', payload)
  })

  it('分页读取指定商品的附件安全元数据', async () => {
    const response = {
      code: 200,
      message: '获取商品附件列表成功。',
      data: { count: 0, page: 2, page_size: 20, total_pages: 2, results: [] },
    }
    requestMock.get.mockResolvedValue({ data: response })

    await expect(getProductAttachmentList(18, { page: 2, page_size: 20 })).resolves.toEqual(response)
    expect(requestMock.get).toHaveBeenCalledWith('/products/18/attachments/', {
      params: { page: 2, page_size: 20 },
    })
  })

  it('使用 JSON 创建外部链接附件', async () => {
    const payload = {
      source_type: 'external_url' as const,
      attachment_type: 'design_source' as const,
      name: '设计源文件',
      notes: '供应商共享链接',
      external_url: 'https://example.com/design.ai',
    }
    const response = { code: 201, message: '商品附件创建成功。', data: { id: 8 } }
    requestMock.post.mockResolvedValue({ data: response })

    await expect(createProductAttachment(18, payload)).resolves.toEqual(response)
    expect(requestMock.post).toHaveBeenCalledWith('/products/18/attachments/', payload)
  })

  it('使用 FormData 创建私有文件附件', async () => {
    const file = new File(['manual'], 'manual.pdf', { type: 'application/pdf' })
    const response = { code: 201, message: '商品附件创建成功。', data: { id: 9 } }
    requestMock.post.mockResolvedValue({ data: response })

    await expect(createProductAttachment(18, {
      source_type: 'file',
      attachment_type: 'manual',
      name: '产品说明书',
      notes: '中文版',
      file,
    })).resolves.toEqual(response)

    const [, formData] = requestMock.post.mock.calls[0] ?? []
    expect(formData).toBeInstanceOf(FormData)
    expect((formData as FormData).get('source_type')).toBe('file')
    expect((formData as FormData).get('attachment_type')).toBe('manual')
    expect((formData as FormData).get('name')).toBe('产品说明书')
    expect((formData as FormData).get('file')).toBe(file)
  })

  it('只修改附件展示信息', async () => {
    const payload = { name: '新版说明书', notes: '2026 版' }
    const response = { code: 200, message: '商品附件修改成功。', data: { id: 9 } }
    requestMock.patch.mockResolvedValue({ data: response })

    await expect(updateProductAttachment(18, 9, payload)).resolves.toEqual(response)
    expect(requestMock.patch).toHaveBeenCalledWith('/products/18/attachments/9/', payload)
  })

  it('删除商品内指定附件', async () => {
    const response = {
      code: 200,
      message: '商品附件删除成功。',
      data: { deleted_attachment_id: 9 },
    }
    requestMock.delete.mockResolvedValue({ data: response })

    await expect(deleteProductAttachment(18, 9)).resolves.toEqual(response)
    expect(requestMock.delete).toHaveBeenCalledWith('/products/18/attachments/9/')
  })

  it('按新增类型下载商品 Excel 模板并保留响应文件名', async () => {
    const blob = new Blob(['excel-template'])
    requestMock.get.mockResolvedValue({
      data: blob,
      headers: { 'content-disposition': 'attachment; filename="products-create.xlsx"' },
    })

    await expect(downloadProductExcelTemplate('create')).resolves.toEqual({
      blob,
      filename: 'products-create.xlsx',
    })
    expect(requestMock.get).toHaveBeenCalledWith(
      '/products/excel/templates/create/',
      { responseType: 'blob' },
    )
  })

  it('使用 FormData 上传商品 Excel 进行只读预览', async () => {
    const file = new File(['excel'], 'products-create.xlsx')
    const response = {
      code: 200,
      message: '商品 Excel 校验预览完成。',
      data: {
        template_version: 'product-template-v1',
        template_type: 'create',
        total_count: 1,
        valid_count: 1,
        invalid_count: 0,
        can_import: true,
        rows: [],
      },
    }
    requestMock.post.mockResolvedValue({ data: response })

    await expect(previewProductExcel(file)).resolves.toEqual(response)
    const [url, formData, config] = requestMock.post.mock.calls[0] ?? []
    expect(url).toBe('/products/excel/preview/')
    expect(formData).toBeInstanceOf(FormData)
    expect((formData as FormData).get('file')).toBe(file)
    expect(config).toEqual({ timeout: 60_000 })
  })

  it('明确确认后调用对应商品 Excel 原子导入接口', async () => {
    const file = new File(['excel'], 'products-update.xlsx')
    const response = {
      code: 200,
      message: '商品 Excel 更新导入成功。',
      data: {
        batch_id: '12ddca4d-d901-4e18-a906-d823c30e3c49',
        template_version: 'product-template-v1',
        template_type: 'update',
        updated_count: 1,
        results: [],
      },
    }
    requestMock.post.mockResolvedValue({ data: response })

    await expect(importProductExcel('update', file)).resolves.toEqual(response)
    const [url, formData, config] = requestMock.post.mock.calls[0] ?? []
    expect(url).toBe('/products/excel/import/update/')
    expect(formData).toBeInstanceOf(FormData)
    expect((formData as FormData).get('file')).toBe(file)
    expect((formData as FormData).get('confirm')).toBe('true')
    expect(config).toEqual({ timeout: 120_000 })
  })

  it('按选中商品和指定字段导出 Excel 并读取文件元数据', async () => {
    const blob = new Blob(['product-export'])
    const payload = {
      scope: 'selected' as const,
      product_ids: [18, 21],
      fields: ['sku', 'name_zh'] as const,
    }
    requestMock.post.mockResolvedValue({
      data: blob,
      headers: {
        'content-disposition': 'attachment; filename="products.xlsx"',
        'x-exported-count': '2',
        'x-includes-sensitive': 'false',
      },
    })

    await expect(exportProductExcel({
      ...payload,
      fields: [...payload.fields],
    })).resolves.toEqual({
      blob,
      filename: 'products.xlsx',
      exportedCount: 2,
      includesSensitive: false,
    })
    expect(requestMock.post).toHaveBeenCalledWith(
      '/products/excel/export/',
      { ...payload, fields: [...payload.fields] },
      { responseType: 'blob', timeout: 120_000 },
    )
  })
})
