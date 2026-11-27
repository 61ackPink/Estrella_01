// 这个文件负责：解析文件响应名称，并以可回收的临时地址触发浏览器下载。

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
