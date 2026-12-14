import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { RouterView } from 'vue-router'

import router from '@/router'
import { usePermissionStore } from '@/stores/permission'

const session = vi.hoisted(() => ({ authenticated: { value: true }, access: vi.fn(), login: vi.fn() }))
vi.mock('@/config/app', () => ({ appConfig: { apiBaseUrl: 'http://localhost' } }))
vi.mock('@/composables/useCurrentUser', () => ({
  useCurrentUser: () => ({
    isLoaded: { value: true }, isAuthenticated: session.authenticated, currentUser: { value: null },
    setCurrentUser: () => { session.authenticated.value = true },
  }),
}))
vi.mock('@/modules/auth/token', () => ({ hasTokens: () => true, saveTokens: vi.fn() }))
vi.mock('@/modules/auth/api', () => ({ login: session.login }))
vi.mock('@/modules/rbac/api', () => ({ getCurrentAccess: session.access }))
vi.mock('@/views/inventory/InventoryWorkspace.vue', () => ({ default: { template: '<p>库存业务内容</p>' } }))
vi.mock('@/views/dashboard/DashboardView.vue', () => ({ default: { template: '<p>仪表盘内容</p>' } }))

const url = '/inventory/stock?warehouse=055#current'
const page = {
  id: 1, code: 'inventory_stock', name: '库存查询', page_type: 'page', page_type_label: '页面',
  parent_id: null, route_path: '/inventory/stock', icon: 'box-seam', component_key: 'inventory-query',
  sort_order: 1, is_visible: true, is_active: true, children: [],
}
const access = { pages: [page], permission_codes: ['inventory.stock.view'], is_root: false }
const failure = { isAxiosError: true, response: { data: { message: '权限服务暂不可用' } } }

beforeEach(() => {
  session.authenticated.value = true
  session.access.mockReset()
  vi.stubGlobal('localStorage', { getItem: () => null })
  vi.stubGlobal('matchMedia', () => ({ matches: false, addEventListener: vi.fn(), removeEventListener: vi.fn() }))
  if (router.hasRoute('managed-page-inventory_stock')) router.removeRoute('managed-page-inventory_stock')
})

afterEach(() => { vi.unstubAllGlobals() })

/** 用项目路由和真实后台布局模拟从地址栏直达，只有权限接口和业务正文使用模拟数据。 */
async function openPage(path: string) {
  const pinia = setActivePinia(createPinia())
  const target = router.resolve(path)
  await router.replace({ path: target.path, query: target.query, hash: target.hash, force: true })
  return mount(RouterView, { global: { plugins: [pinia, router] } })
}

it('未登录直达动态地址，保留完整登录回跳地址且不读权限', async () => {
  setActivePinia(createPinia())
  session.authenticated.value = false
  await router.push(url)
  expect(router.currentRoute.value.name).toBe('login')
  expect(router.currentRoute.value.query.redirect).toBe(url)
  expect(session.access).not.toHaveBeenCalled()
})

it('登录后权限服务异常，直接在原地址重试，无需重复登录', async () => {
  session.authenticated.value = false
  session.login.mockResolvedValueOnce({ data: { user: {} }, message: '登录成功' })
  session.access.mockRejectedValueOnce(failure).mockRejectedValueOnce(failure)
  const view = await openPage(url)
  try {
    await view.get('#login-username').setValue('tester')
    await view.get('#login-password').setValue('test-only')
    await view.get('form').trigger('submit')
    await flushPromises()
    expect(router.currentRoute.value.fullPath).toBe(url)
    expect(view.text()).toContain('权限服务暂不可用')
    await view.get('.app-data-state button').trigger('click')
    await flushPromises()
    expect(view.get('.app-data-state button').text()).toBe('重新加载')
    expect(session.login).toHaveBeenCalledTimes(1)
    expect(session.access).toHaveBeenCalledTimes(2)
  } finally {
    view.unmount()
  }
})

it('退出账号后旧请求迟到，不能覆盖新账号的权限', async () => {
  const store = usePermissionStore(setActivePinia(createPinia()))
  let finishOld!: (response: unknown) => void
  session.access.mockReturnValueOnce(new Promise((resolve) => { finishOld = resolve }))
    .mockResolvedValueOnce({ data: { ...access, pages: [], permission_codes: ['roles.view'] } })
  const pending = store.loadAccess()
  store.clearAccess()
  void store.loadAccess()
  await flushPromises()
  finishOld({ data: access })
  await pending
  expect(store.permissionCodes).toEqual(['roles.view'])
  expect(store.pages).toEqual([])
  expect(store.isLoading).toBe(false)
})

it('权限加载失败留在原地址，连续重试只读一次，成功后恢复动态页面', async () => {
  let finish!: (response: unknown) => void
  session.access.mockRejectedValueOnce(failure)
    .mockReturnValueOnce(new Promise((resolve) => { finish = resolve }))
  const view = await openPage(url)
  try {
    expect(view.text()).toContain('权限服务暂不可用')
    expect(view.text()).not.toContain('库存业务内容')
    const retry = view.get('.app-data-state button')
    await Promise.all([retry.trigger('click'), retry.trigger('click')])
    await flushPromises()
    expect(view.text()).toContain('正在重新加载权限')
    expect(session.access).toHaveBeenCalledTimes(2)
    finish({ data: access })
    await flushPromises()
    expect(router.currentRoute.value.fullPath).toBe(url)
    expect(router.currentRoute.value.meta.pageCode).toBe(page.code)
    expect(view.text()).toContain('库存业务内容')
    expect(view.text()).not.toContain('权限服务暂不可用')
  } finally {
    view.unmount()
  }
})

it('已登记的页面在权限失败时不挂载，重试仍缺少查看权限则回仪表盘', async () => {
  const pinia = setActivePinia(createPinia())
  session.access.mockResolvedValueOnce({ data: access })
  await router.push('/inventory/stock?register=1')
  usePermissionStore(pinia).clearAccess()
  session.access.mockRejectedValueOnce(failure).mockResolvedValueOnce({ data: { ...access, permission_codes: [] } })
  await router.push(url)
  const view = mount(RouterView, { global: { plugins: [pinia, router] } })
  try {
    expect(view.text()).not.toContain('库存业务内容')
    await view.get('.app-data-state button').trigger('click')
    await flushPromises()
    expect(router.currentRoute.value.name).toBe('dashboard')
    expect(view.text()).toContain('仪表盘内容')
  } finally {
    view.unmount()
  }
})
