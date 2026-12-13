import { createPinia, setActivePinia } from 'pinia'
import { expect, it, vi } from 'vitest'

import type { PageNode } from '@/modules/rbac/types'
import { usePermissionStore } from '@/stores/permission'

vi.mock('@/config/app', () => ({ appConfig: { apiBaseUrl: 'http://localhost' } }))
vi.mock('@/composables/useCurrentUser', () => ({
  useCurrentUser: () => ({ isLoaded: { value: true }, isAuthenticated: { value: true } }),
}))

it('新版连接和库存使用独立路由，旧组合组件无法注册', async () => {
  const { default: router } = await import('@/router')
  const permission = usePermissionStore(setActivePinia(createPinia()))
  const connectionPage: PageNode = {
    id: 1, code: 'integrations_connection', name: '第三方连接管理', page_type: 'page',
    page_type_label: '页面', parent_id: null, route_path: '/integrations/connections',
    icon: 'gear', component_key: 'integration-connections', sort_order: 3,
    is_visible: true, is_active: true, children: [],
  }
  const inventoryPage: PageNode = {
    ...connectionPage, id: 2, code: 'inventory_stock', name: '库存查询',
    route_path: '/inventory/stock', component_key: 'inventory-query',
  }
  const legacyBundlePage: PageNode = {
    ...connectionPage, id: 3, code: 'overseas_warehouse_bundles', name: '组合查询',
    route_path: '/overseas-warehouse/bundles', component_key: 'inventory-bundle-query',
  }
  const bundlePage: PageNode = {
    ...legacyBundlePage, id: 4, code: 'inventory_bundles', route_path: '/inventory/bundles',
  }
  permission.isLoaded = true
  permission.pages = [connectionPage, inventoryPage, legacyBundlePage, bundlePage]
  permission.permissionCodes = ['integrations.connection.view', 'inventory.stock.view']

  await router.push(connectionPage.route_path)
  expect(router.currentRoute.value.meta.pageTitle).toBe('第三方连接管理')
  await router.push(inventoryPage.route_path)
  expect(router.currentRoute.value.meta.pageTitle).toBe('库存查询')
  expect(router.hasRoute('managed-page-overseas_warehouse_bundles')).toBe(false)
  await router.push(bundlePage.route_path)
  expect(router.currentRoute.value.path).not.toBe(bundlePage.route_path)
  permission.permissionCodes = ['inventory.bundles.view']
  await router.push(bundlePage.route_path)
  expect(router.currentRoute.value.meta.pageCode).toBe('inventory_bundles')
})
