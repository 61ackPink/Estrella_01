// 统一处理登录会话失效，避免多个请求同时失败时重复跳转和提示

type SessionExpiredHandler = () => void

let sessionExpiredHandler: SessionExpiredHandler | null = null
let hasNotifiedSessionExpired = false

// ============ 登记全站会话失效处理 ==========
export function setSessionExpiredHandler(handler: SessionExpiredHandler) {
  sessionExpiredHandler = handler
}

// ============ 通知登录会话已经失效 ==========
export function notifySessionExpired() {
  if (hasNotifiedSessionExpired) return

  hasNotifiedSessionExpired = true
  sessionExpiredHandler?.()
}

// ============ 登录成功后允许再次处理会话失效 ==========
export function resetSessionExpiredState() {
  hasNotifiedSessionExpired = false
}
