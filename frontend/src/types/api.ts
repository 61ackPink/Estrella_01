// ============ 后端成功响应 ============
export interface ApiResponse<T> {
  code: number
  message: string
  data: T
}

// ============ 后端字段错误 ============
export type ApiFieldErrors = Record<string, unknown>

// ============ 后端失败响应 ============
export interface ApiErrorResponse {
  code: number
  message: string
  data: null
  errors: ApiFieldErrors
}
