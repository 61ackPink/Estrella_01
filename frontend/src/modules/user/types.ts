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

// ============ 修改个人资料参数 ============
export interface UpdateProfileParams {
  nickname: string
  email: string
  avatar?: File
}

// ============ 修改密码参数 ============
export interface ChangePasswordParams {
  old_password: string
  new_password: string
  confirm_password: string
}