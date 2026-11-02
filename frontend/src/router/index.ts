import { createRouter, createWebHistory } from 'vue-router'

import LoginView from '@/views/auth/LoginView.vue'
import AdminLayout from '@/layouts/AdminLayout.vue'

const router = createRouter({
  history: createWebHistory(import.meta.env.BASE_URL),
  routes: [
    {
      path: '/',
      redirect: '/login',
    },
    {
      path: '/login',
      name: 'login',
      component: LoginView,
      meta: {
        title: 'Estrella · 登录与申请加入',
      },
    },
    {
      path: '/admin',
      name: 'admin',
      component: AdminLayout,
      meta: {
        title: 'Estrella · 后台管理',
      },
    },
  ],
})

// ============ 切换页面标题 ============
router.afterEach((to) => {
  document.title = typeof to.meta.title === 'string' ? to.meta.title : 'Estrella'
})

export default router
