/**
 * 这个文件负责：
 * 1. 配置后端请求地址；
 * 2. 给请求自动加上 Access Token；
 * 3. 后面还会在这里处理 Token 自动刷新。
 */
import axios from 'axios'

import { appConfig } from '@/config/app'
import { getAccessToken } from '@/modules/auth/token'

// ============ 公共请求配置 ============
const request = axios.create({
  baseURL: `${appConfig.apiBaseUrl}/api`,
  timeout: 15_000,
  headers: {
    'Content-Type': 'application/json',
  },
})

// ============ 请求前处理 ============
request.interceptors.request.use(
  (config) => {
    const accessToken = getAccessToken()

    if (accessToken) {
      config.headers.Authorization = `Bearer ${accessToken}`
    }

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
