// ============ 消息类型 ============
export type MessageType = 'info' | 'success' | 'warning' | 'error'

export interface MessageOptions {
  title?: string
  duration?: number
}

export interface AppMessageItem {
  id: number
  type: MessageType
  title: string
  text: string
  duration: number
  leaving: boolean
}
