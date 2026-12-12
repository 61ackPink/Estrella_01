// 这个文件负责：登记后端页面可以选择的前端 Vue 组件

import type { RouteComponent } from 'vue-router'

interface PageComponentDefinition {
  label: string
  component: () => Promise<RouteComponent>
  permissionCode: string
  alternativePermissionCode?: string
}

export const pageComponentRegistry: Record<string, PageComponentDefinition> = {
  'user-management': {
    label: '用户管理',
    component: () => import('@/views/user-management/UserManagementView.vue'),
    permissionCode: 'users.view',
  },
  'role-management': {
    label: '角色管理',
    component: () => import('@/views/rbac/RoleManagementView.vue'),
    permissionCode: 'roles.view',
  },
  'page-management': {
    label: '页面管理',
    component: () => import('@/views/rbac/PageManagementView.vue'),
    permissionCode: 'pages.view',
  },
  'permission-management': {
    label: '操作权限管理',
    component: () => import('@/views/rbac/PermissionManagementView.vue'),
    permissionCode: 'permissions.view',
  },
  'audit-log-management': {
    label: '操作日志',
    component: () => import('@/views/audit-log/AuditLogManagementView.vue'),
    permissionCode: 'audit_logs.view',
  },
  'asset-management': {
    label: '图片资源',
    component: () => import('@/views/assets/AssetManagementView.vue'),
    permissionCode: 'assets.view',
  },
  'product-management': {
    label: '商品管理',
    component: () => import('@/views/products/ProductManagementView.vue'),
    permissionCode: 'products.view',
  },
  'product-taxonomy-management': {
    label: '商品分类与标签',
    component: () => import('@/views/products/ProductTaxonomyManagementView.vue'),
    permissionCode: 'products_taxonomy.view',
  },
  'overseas-warehouse-configuration': {
    label: '海外仓配置',
    component: () => import('@/views/overseas-warehouse/OverseasWarehouseWorkspace.vue'),
    permissionCode: 'integrations.connection.view',
    alternativePermissionCode: 'overseas_warehouse.view',
  },
  'inventory-query': {
    label: '库存查询',
    component: () => import('@/views/inventory/InventoryQueryView.vue'),
    permissionCode: 'inventory.view',
  },
  'inventory-bundle-query': {
    label: '组合查询',
    component: () => import('@/views/inventory/InventoryBundleQueryView.vue'),
    permissionCode: 'inventory_bundles.view',
  },
}

export const pageComponentOptions = Object.entries(pageComponentRegistry).map(
  ([value, item]) => ({ label: `${item.label}（${value}）`, value }),
)
