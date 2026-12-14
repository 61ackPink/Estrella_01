// 配置页面地址，并控制哪些页面需要登录

import {
  createRouter,
  createWebHistory,
} from 'vue-router'

import { useCurrentUser } from '@/composables/useCurrentUser'
import { getApiErrorMessage } from '@/api/error'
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
/** 按页面树登记路由，已经登记过的页面不用重复添加。 */
function registerPageRoutes(nodes: PageNode[]) {
  let addedRoute = false

  /** 逐层找到页面，确认它可以使用对应的组件。 */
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
      // 新旧组合页面沿用了同一个组件键，旧页面不能挂载新版组件。
      if (definition.pageCode && definition.pageCode !== page.code) return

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
          // 后端登记的页面也可能在 /inventory 等路径下，直达时同样需要登录和加载权限。
          path: '/:pathMatch(.*)*',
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
/** 先恢复账号和权限，再匹配动态页面，避免权限未读取时直接进入业务组件。 */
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
      name: 'dashboard',
    }
  }

  // 已登录用户刷新页面时，一并恢复菜单和操作权限。
  if (
    currentUser.isAuthenticated.value &&
    !permissionStore.isLoaded
  ) {
    try {
      await permissionStore.loadAccess()
    } catch (error) {
      to.meta.accessError = getApiErrorMessage(error)
    }
    // 读取期间会话可能已经失效，不能把退出登录当成普通网络故障。
    if (!currentUser.isAuthenticated.value) return { name: 'login', query: { redirect: to.fullPath } }
    if (!permissionStore.isLoaded) {
      // 只标记本次导航，重试时重新匹配，不能把错误写进持久的路由配置。
      to.meta.accessError ||= '未能获取当前账号的菜单和权限，请重试。'
      to.meta.title = 'Estrella · 权限加载失败'
      to.meta.pageTitle = '权限加载失败'
      return true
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
    return { name: 'dashboard' }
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
    return { name: 'dashboard' }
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
    return { name: 'dashboard' }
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
