import axios from 'axios'

import type { ApiErrorResponse } from '@/types/api'

/**
 * 这个文件负责：
 * 1. 读取后端返回的错误；
 * 2. 整理成可以直接显示给用户的文字。
 */

// ============ 查找第一条错误文字 ============
/** 从嵌套的字段错误中找到第一条可展示的提示。 */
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

// ============ 获取 HTTP 状态和业务错误编码 ============
/** 读取 HTTP 状态码，未收到响应时返回 null。 */
export function getApiErrorStatus(error: unknown) {
  if (!axios.isAxiosError<ApiErrorResponse>(error)) return null
  return error.response?.status ?? null
}

/** 读取后端 errors.code 中的业务错误编码，便于页面区分处理。 */
export function getApiErrorCode(error: unknown) {
  if (!axios.isAxiosError<ApiErrorResponse>(error)) return null

  const code = error.response?.data.errors?.code
  return typeof code === 'string' ? code : null
}

/** 读取指定错误字段中的文字列表，忽略非字符串项。 */
export function getApiErrorStringList(error: unknown, field: string) {
  if (!axios.isAxiosError<ApiErrorResponse>(error)) return []

  const value = error.response?.data.errors?.[field]
  if (!Array.isArray(value)) return []

  return value.filter((item): item is string => typeof item === 'string')
}

// ============ 获取请求错误文字 ============
/** 优先展示后端的具体提示，网络异常或缺少提示时使用备用文案。 */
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

// ============ 获取后端字段错误 ============
/** 把字段错误整理为输入框提示，跳过整条请求的错误。 */
export function getApiFieldErrors(error: unknown) {
  const fieldErrors: Record<string, string> = {}

  if (!axios.isAxiosError<ApiErrorResponse>(error)) {
    return fieldErrors
  }

  const errors = error.response?.data.errors

  if (!errors || typeof errors !== 'object' || Array.isArray(errors)) {
    return fieldErrors
  }

  for (const [field, value] of Object.entries(errors)) {
    // non_field_errors 是整条请求的错误，不属于某一个输入框。
    // code 在业务表单里可能就是“编码”字段，不能在这里过滤。
    if (field === 'message' || field === 'non_field_errors') {
      continue
    }

    const message = findErrorMessage(value)

    if (message) {
      fieldErrors[field] = message
    }
  }

  return fieldErrors
}
