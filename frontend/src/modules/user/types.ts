// 当前用户相关的数据类型

// ============ 用户信息 ============
export interface UserInfo {
  id: number
  username: string
  nickname: string
  avatar: string | null
  email: string | null
  status: string
  role_id: number | null
  is_root: boolean
}