// 这个文件负责解析文件名与文件请求的错误，并触发浏览器下载。

import axios from 'axios'

// ============ 文件请求错误 ============
/** 还原文件请求里的错误信息，再交给页面统一处理。 */
export async function normalizeBlobApiError(error: unknown): Promise<never> {
  // 文件接口的 JSON 错误也会被读成 Blob，转回 JSON 后可交给统一错误处理。
  if (axios.isAxiosError(error) && error.response?.data instanceof Blob) {
    try {
      const parsed = JSON.parse(await error.response.data.text()) as unknown
      if (parsed && typeof parsed === 'object') error.response.data = parsed
    } catch {
      // 非 JSON 错误保留原响应，由统一错误处理提供默认文案。
    }
  }

  throw error
}

// ============ 读取下载文件名 ============
/** 优先读取响应头里经过编码的文件名，无法取到时使用备用名称。 */
export function getDownloadFilename(contentDisposition: unknown, fallback: string) {
  if (typeof contentDisposition !== 'string') return fallback

  const encodedMatch = contentDisposition.match(/filename\*=UTF-8''([^;]+)/i)
  if (encodedMatch?.[1]) {
    try {
      return decodeURIComponent(encodedMatch[1])
    } catch {
      return encodedMatch[1]
    }
  }

  return contentDisposition.match(/filename="?([^";]+)"?/i)?.[1] || fallback
}

// ============ 浏览器下载 ============
/** 用临时地址触发浏览器下载，随后回收地址。 */
export function downloadBlob(blob: Blob, filename: string) {
  const objectUrl = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = objectUrl
  link.download = filename
  document.body.appendChild(link)
  link.click()
  link.remove()

  // 延后释放地址，避免部分浏览器在下载任务读取文件前失去 Blob。
  window.setTimeout(() => URL.revokeObjectURL(objectUrl), 30_000)
}
