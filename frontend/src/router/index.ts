// 配置页面地址，并控制哪些页面需要登录

import {
  createRouter,
  createWebHistory,
} from 'vue-router'

import { useCurrentUser } from '@/composables/useCurrentUser'
import { useMessage } from '@/composables/useMessage'
import type { PageNode } from '@/modules/rbac/types'
import { pageComponentRegistry } from '@/router/pageComponents'
import { usePermissionStore } from '@/stores/permission'
import AdminLayout from '@/layouts/AdminLayout.vue'
import LoginView from '@/views/auth/LoginView.vue'

// 动态页面在权限接口返回前先由这个空页面接住，避免刷新时出现“没有匹配路由”的警告。
const AdminDynamicRoutePlaceholder = {
  render: () => null,
}

// ============ 根据后端页面树登记前端路由 ============
function registerPageRoutes(nodes: PageNode[]) {
  let addedRoute = false

  function register(items: PageNode[]) {
    items.forEach((page) => {
      if (page.page_type === 'directory') {
        register(page.children)
        return
      }

      const definition = page.component_key
        ? pageComponentRegistry[page.component_key]
        : undefined
      const routeName = `managed-page-${page.code}`

      if (!definition || router.hasRoute(routeName)) return

      router.addRoute('admin', {
        path: page.route_path,
        name: routeName,
        component: definition.component,
        meta: {
          title: `Estrella · ${page.name}`,
          pageTitle: page.name,
          pageCode: page.code,
          pageIcon: page.icon,
          permissionCode: definition.permissionCode,
          alternativePermissionCode: definition.alternativePermissionCode,
        },
      })
      addedRoute = true
    })
  }

  register(nodes)
  return addedRoute
}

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
          path: ':pathMatch(.*)*',
          name: 'admin-dynamic-placeholder',
          component: AdminDynamicRoutePlaceholder,
          meta: {
            title: 'Estrella · 正在加载页面',
            requiresAuth: true,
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

  const addedRoute = registerPageRoutes(permissionStore.pages)

  // 刷新动态页面时，第一次匹配发生在路由注册之前，需要重新匹配一次。
  if (
    addedRoute &&
    (!to.name || to.name === 'admin-dynamic-placeholder')
  ) {
    return to.fullPath
  }

  // 权限加载完成后仍然只能匹配占位页，说明页面不存在或前端没有登记对应组件。
  if (
    to.name === 'admin-dynamic-placeholder' &&
    permissionStore.isLoaded
  ) {
    message.warning('页面不存在或暂未接入')
    return { name: 'admin' }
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
  const alternativePermissionCode = to.meta.alternativePermissionCode

  if (
    permissionCode &&
    permissionStore.isLoaded &&
    !permissionStore.hasPermission(permissionCode) &&
    !(typeof alternativePermissionCode === 'string' && permissionStore.hasPermission(alternativePermissionCode))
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
