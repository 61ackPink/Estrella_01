// 这个文件负责获取综合总览及各业务仪表盘数据

import request from '@/api/request'
import type {
  OverviewDashboardSummary,
  ProductDashboardSummary,
  SystemDashboardSummary,
} from '@/modules/dashboard/types'
import type { ApiResponse } from '@/types/api'

// ============ 综合总览 ============
/**
 * 读取综合总览，后端按当前用户的权限返回各模块摘要。
 *
 * 接口：GET /api/dashboard/overview/
 * 权限：需要登录
 */
export async function getOverviewDashboard() {
  const response = await request.get<ApiResponse<OverviewDashboardSummary>>(
    '/dashboard/overview/',
  )

  return response.data
}

// ============ 系统管理统计 ============
/**
 * 读取系统管理面板，只展示后端允许当前用户查看的统计。
 *
 * 接口：GET /api/dashboard/system/
 * 权限：需要登录
 */
export async function getSystemDashboard() {
  const response = await request.get<ApiResponse<SystemDashboardSummary>>(
    '/dashboard/system/',
  )

  return response.data
}

// ============ 商品管理统计 ============
/**
 * 读取商品面板，商品、分类、标签和图片统计按用户权限返回。
 *
 * 接口：GET /api/dashboard/products/
 * 权限：需要登录
 */
export async function getProductDashboard() {
  const response = await request.get<ApiResponse<ProductDashboardSummary>>(
    '/dashboard/products/',
  )

  return response.data
}
