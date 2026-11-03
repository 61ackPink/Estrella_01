// 用户管理列表、筛选和分页使用的数据类型

export type UserStatus =
  | 'pending_review'
  | 'active'
  | 'disabled'
  | 'rejected'

export interface ManagedUser {
  id: number
  username: string
  nickname: string
  avatar: string | null
  email: string | null
  status: UserStatus
  status_label: string
  role_id: number | null
  role_name: string | null
  role_code: string | null
  is_root: boolean
  last_login: string | null
  created_at: string
  updated_at: string
  reviewed_at: string | null
  reviewed_by_id: number | null
  reviewed_by_name: string | null
  review_reason: string
}

export interface UserListParams {
  keyword?: string
  status?: UserStatus | ''
  page?: number
  page_size?: number
}

export interface UserListData {
  count: number
  page: number
  page_size: number
  total_pages: number
  results: ManagedUser[]
}

export interface UpdateManagedUserParams {
  status?: Extract<UserStatus, 'active' | 'disabled'>
  role_id?: number | null
}

// ============ 用户审核 ============
export type UserReviewResult = 'approved' | 'rejected'

export interface ReviewUserParams {
  result: UserReviewResult
  reason?: string
}
