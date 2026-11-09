// 配置页面地址，并控制哪些页面需要登录

import {
  createRouter,
  createWebHistory,
} from 'vue-router'

import { useCurrentUser } from '@/composables/useCurrentUser'
import { useMessage } from '@/composables/useMessage'
import { usePermissionStore } from '@/stores/permission'
import AdminLayout from '@/layouts/AdminLayout.vue'
import LoginView from '@/views/auth/LoginView.vue'

const router = createRouter({
  history: createWebHistory(import.meta.env.BASE_URL),

  routes: [
    {
      path: '/',
      redirect: '/admin',
    },
    {
      path: '/login',
      name: 'login',
      component: LoginView,
      meta: {
        title: 'Estrella · 登录与申请加入',
        guestOnly: true,
      },
    },
    {
      path: '/admin',
      name: 'admin',
      component: AdminLayout,
      meta: {
        title: 'Estrella · 后台管理',
        requiresAuth: true,
      },
      children: [
        {
          path: '',
          name: 'dashboard',
          component: () =>
            import('@/views/dashboard/DashboardView.vue'),
          meta: {
            title: 'Estrella · 仪表盘',
            pageTitle: '仪表盘',
          },
        },
        {
          path: 'profile',
          name: 'profile',
          component: () =>
            import('@/views/user/ProfileView.vue'),
          meta: {
            title: 'Estrella · 个人资料',
            pageTitle: '个人资料',
          },
        },
        {
          path: 'users',
          name: 'user-management',
          component: () =>
            import('@/views/user-management/UserManagementView.vue'),
          meta: {
            title: 'Estrella · 用户与权限',
            pageTitle: '用户与权限',
            pageCode: 'system_user',
            permissionCode: 'users.view',
          },
        },
        {
          path: 'roles',
          name: 'role-management',
          component: () =>
            import('@/views/rbac/RoleManagementView.vue'),
          meta: {
            title: 'Estrella · 角色管理',
            pageTitle: '角色管理',
            pageCode: 'system_role',
            permissionCode: 'roles.view',
          },
        },
        {
          path: 'pages',
          name: 'page-management',
          component: () =>
            import('@/views/rbac/PageManagementView.vue'),
          meta: {
            title: 'Estrella · 页面管理',
            pageTitle: '页面管理',
            pageCode: 'system_page',
            permissionCode: 'pages.view',
          },
        },
        {
          path: 'permissions',
          name: 'permission-management',
          component: () =>
            import('@/views/rbac/PermissionManagementView.vue'),
          meta: {
            title: 'Estrella · 权限管理',
            pageTitle: '权限管理',
            pageCode: 'system_permission',
            permissionCode: 'permissions.view',
          },
        },
      ],
    },
  ],
})

// ============ 登录状态检查 ============
router.beforeEach(async (to) => {
  const currentUser = useCurrentUser()
  const permissionStore = usePermissionStore()
  const message = useMessage()

  // 刷新页面时，先根据本地 JWT 恢复当前用户。
  if (!currentUser.isLoaded.value) {
    await currentUser.loadCurrentUser()
  }

  // 没登录时，不能进入后台页面。
  if (
    to.meta.requiresAuth &&
    !currentUser.isAuthenticated.value
  ) {
    return {
      name: 'login',
      query: {
        redirect: to.fullPath,
      },
    }
  }

  // 已经登录时，不需要再次进入登录页。
  if (
    to.meta.guestOnly &&
    currentUser.isAuthenticated.value
  ) {
    return {
      name: 'admin',
    }
  }

  // 已登录用户刷新页面时，一并恢复菜单和操作权限。
  if (
    currentUser.isAuthenticated.value &&
    !permissionStore.isLoaded
  ) {
    try {
      await permissionStore.loadAccess()
    } catch {
      // 权限加载失败交给具体页面显示，不能误判为退出登录。
    }
  }

  const pageCode = typeof to.meta.pageCode === 'string'
    ? to.meta.pageCode
    : ''

  if (
    pageCode &&
    permissionStore.isLoaded &&
    !permissionStore.hasPage(pageCode)
  ) {
    message.warning('你没有访问这个页面的权限')
    return { name: 'admin' }
  }

  const permissionCode = typeof to.meta.permissionCode === 'string'
    ? to.meta.permissionCode
    : ''

  if (
    permissionCode &&
    permissionStore.isLoaded &&
    !permissionStore.hasPermission(permissionCode)
  ) {
    message.warning('你没有执行这个操作的权限')
    return { name: 'admin' }
  }

  return true
})

// ============ 切换页面标题 ============
router.afterEach((to) => {
  document.title =
    typeof to.meta.title === 'string'
      ? to.meta.title
      : 'Estrella'
})

export default router
