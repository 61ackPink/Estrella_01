import axios from 'axios'

import type { ApiErrorResponse } from '@/types/api'

/**
 * 这个文件负责：
 * 1. 读取后端返回的错误；
 * 2. 整理成可以直接显示给用户的文字。
 */

// ============ 查找第一条错误文字 ============
function findErrorMessage(value: unknown): string | null {
  if (typeof value === 'string') {
    return value
  }

  if (Array.isArray(value)) {
    for (const item of value) {
      const message = findErrorMessage(item)

      if (message) {
        return message
      }
    }
  }

  if (value && typeof value === 'object') {
    const errors = value as Record<string, unknown>

    // 后端同时返回 code 和 message 时，优先显示中文消息。
    const message = findErrorMessage(errors.message)

    if (message) {
      return message
    }

    for (const [key, item] of Object.entries(errors)) {
      if (key === 'code') continue

      const fieldMessage = findErrorMessage(item)

      if (fieldMessage) {
        return fieldMessage
      }
    }
  }

  return null
}

// ============ 获取请求错误文字 ============
export function getApiErrorMessage(error: unknown) {
  if (!axios.isAxiosError<ApiErrorResponse>(error)) {
    return '操作失败，请稍后重试'
  }

  if (!error.response) {
    return '无法连接服务器，请检查网络'
  }

  return (
    findErrorMessage(error.response.data.errors) ||
    error.response.data.message ||
    '操作失败，请稍后重试'
  )
}