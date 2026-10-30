const apiBaseUrl = import.meta.env.VITE_API_BASE_URL.trim()

if (!apiBaseUrl) {
  throw new Error('缺少 VITE_API_BASE_URL 环境变量。')
}

export const appConfig = {
  apiBaseUrl: apiBaseUrl.replace(/\/+$/, ''),
} as const
