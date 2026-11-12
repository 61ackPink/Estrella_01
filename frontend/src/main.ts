import './assets/main.css'
import 'bootstrap-icons/font/bootstrap-icons.css'

import { createPinia } from 'pinia'
import { createApp } from 'vue'
import App from './App.vue'
import { useCurrentUser } from '@/composables/useCurrentUser'
import { useMessage } from '@/composables/useMessage'
import { setSessionExpiredHandler } from '@/modules/auth/session'
import router from './router'
import { usePermissionStore } from '@/stores/permission'

const app = createApp(App)
const pinia = createPinia()

app.use(pinia)

// ============ 登录会话失效后的统一收尾 ==========
const currentUser = useCurrentUser()
const permissionStore = usePermissionStore()
const message = useMessage()

setSessionExpiredHandler(() => {
  currentUser.clearCurrentUser()
  permissionStore.clearAccess()
  message.warning('登录状态已失效，请重新登录')

  // 初次进入页面时可能仍在执行路由守卫，延后跳转可避免打断当前导航。
  window.setTimeout(() => {
    const currentRoute = router.currentRoute.value

    if (currentRoute.name === 'login') return

    void router.replace({
      name: 'login',
      query: {
        redirect: currentRoute.fullPath,
      },
    })
  }, 0)
})

app.use(router)

app.mount('#app')
