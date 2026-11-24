import { describe, expect, it } from 'vitest'

import { getApiErrorStringList } from '@/api/error'

describe('getApiErrorStringList', () => {
  it('只返回指定错误字段中的字符串项目', () => {
    const error = {
      isAxiosError: true,
      response: {
        data: {
          errors: {
            missing_fields: ['sku', 42, 'images'],
          },
        },
      },
    }

    expect(getApiErrorStringList(error, 'missing_fields')).toEqual(['sku', 'images'])
  })

  it('非 Axios 错误返回空数组', () => {
    expect(getApiErrorStringList(new Error('failed'), 'missing_fields')).toEqual([])
  })
})
