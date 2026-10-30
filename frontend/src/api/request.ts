import axios from 'axios'

import { appConfig } from '@/config/app'

// ============ 公共请求配置 ============
const request = axios.create({
  baseURL: `${appConfig.apiBaseUrl}/api`,
  timeout: 15_000,
  headers: {
    'Content-Type': 'application/json',
  },
})

// ============ 请求前处理 ============
// JWT 请求头会在后面的登录阶段加入。
request.interceptors.request.use(
  (config) => {
    return config
  },
  (error: unknown) => {
    return Promise.reject(error)
  },
)

// ============ 响应后处理 ============
// Token 自动刷新和统一错误处理会在后面的阶段加入。
request.interceptors.response.use(
  (response) => {
    return response
  },
  (error: unknown) => {
    return Promise.reject(error)
  },
)

export default request
