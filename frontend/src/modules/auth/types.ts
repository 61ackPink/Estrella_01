// 认证数据类型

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

// ============ 登录参数 ============
export interface LoginParams {
  username: string
  password: string
}

// ============ JWT 数据 ============
export interface AuthTokens {
  access_token: string
  refresh_token: string
}

// ============ 登录结果 ============
export interface LoginResult extends AuthTokens {
  user: UserInfo
}

// ============ 申请加入参数 ============
export interface RegisterParams {
  username: string
  email?: string
  password: string
  password_confirm: string
}

// ============ 申请加入结果 ============
export interface RegisterResult {
  id: number
  username: string
  nickname: string
  email: string | null
  status: string
}

// ============ 刷新 JWT 参数 ============
export interface RefreshTokenParams {
  refresh_token: string
}

// ============ 刷新 JWT 结果 ============
export interface RefreshTokenResult {
  access_token: string
}