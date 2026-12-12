import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'

import AdminLayout from '@/layouts/AdminLayout.vue'
import type { PageNode } from '@/modules/rbac/types'
import { usePermissionStore } from '@/stores/permission'

vi.mock('@/config/app', () => ({ appConfig: { apiBaseUrl: 'http://localhost' } }))

let viewport: EventTarget & { matches: boolean }

beforeEach(() => {
  const storage = new Map<string, string>()
  vi.stubGlobal('localStorage', {
    getItem: (key: string) => storage.get(key) ?? null,
    setItem: (key: string, value: string) => storage.set(key, value),
  })
  viewport = Object.assign(new window.EventTarget(), { matches: false })
  vi.stubGlobal('matchMedia', () => viewport)
})

afterEach(() => {
  vi.restoreAllMocks()
  vi.unstubAllGlobals()
})

/** 准备两组有权限的页面和一个独立入口，使用真实路由检查导航。 */
async function mountLayout(path: string) {
  const blankPage = { render: () => null }
  const router = createRouter({
    history: createMemoryHistory(),
    routes: ['/admin', '/products', '/categories', '/roles', '/inventory']
      .map((path) => ({ path, component: blankPage })),
  })
  await router.push(path)
  const pinia = createPinia()
  const permissions = usePermissionStore(pinia)
  permissions.pages = [
    menuPage(1, 'products', '商品管理', '', [
      menuPage(2, 'product-list', '商品主档', '/products'),
      { ...menuPage(3, 'categories', '分类与标签', '/categories'), icon: 'bi-tags' },
    ]),
    menuPage(4, 'system', '系统管理', '', [menuPage(5, 'roles', '角色管理', '/roles')]),
    menuPage(6, 'inventory', '库存查询', '/inventory'),
  ]
  permissions.isLoaded = true
  return { router, view: mount(AdminLayout, { global: { plugins: [pinia, router] } }) }
}

/** 生成测试导航中的目录或页面。 */
function menuPage(id: number, code: string, name: string, routePath: string, children: PageNode[] = []): PageNode {
  return {
    id, code, name, route_path: routePath, children, page_type: children.length ? 'directory' : 'page',
    page_type_label: '', parent_id: null, icon: 'bi-box', component_key: null, sort_order: id,
    is_visible: true, is_active: true,
  }
}

it('桌面浮层跟随模块按钮，靠近底部时上移，收窄后仍可选页', async () => {
  const { router, view } = await mountLayout('/categories')
  const modules = view.findAll('.sidebar-module-button')
  const products = modules.find((button) => button.text() === '商品管理')!
  const system = modules.find((button) => button.text() === '系统管理')!
  const bounds = new Map<Element, DOMRect>([
    [products.element, new DOMRect(12, 150, 184, 44)],
    [system.element, new DOMRect(12, window.innerHeight - 50, 184, 44)],
  ])
  vi.spyOn(HTMLElement.prototype, 'getBoundingClientRect').mockImplementation(function (this: HTMLElement) {
    return bounds.get(this) ?? new DOMRect(0, 0, 224, 120)
  })

  expect(view.find('.sidebar-page-flyout').exists()).toBe(false)
  await products.trigger('click')
  await flushPromises()
  const flyout = view.get<HTMLElement>('.sidebar-page-flyout')
  expect(flyout.element.style.left).toBe('204px')
  expect(flyout.element.style.top).toBe('150px')
  expect(flyout.get('[aria-current="page"]').text()).toBe('分类与标签')
  expect(flyout.get('[aria-current="page"] .nav-icon').classes()).toContain('bi-tags')
  expect(router.currentRoute.value.path).toBe('/categories')

  await system.trigger('click')
  await flushPromises()
  expect(flyout.element.style.top).toBe(`${window.innerHeight - 128}px`)
  expect(flyout.get('.nav-link').text()).toBe('角色管理')
  window.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape' }))
  await flushPromises()
  expect(view.find('.sidebar-page-flyout').exists()).toBe(false)

  await products.trigger('click')
  document.body.dispatchEvent(new MouseEvent('pointerdown', { bubbles: true }))
  await flushPromises()
  expect(view.find('.sidebar-page-flyout').exists()).toBe(false)

  await view.get('[aria-label="折叠侧边栏"]').trigger('click')
  await system.trigger('click')
  expect(view.classes()).toContain('is-sidebar-collapsed')
  const roleLink = view.get('.sidebar-page-flyout .nav-link')
  expect(roleLink.get('.nav-icon').classes()).toContain('bi-box')
  await roleLink.trigger('click')
  await flushPromises()
  expect(router.currentRoute.value.path).toBe('/roles')
  expect(view.find('.sidebar-page-flyout').exists()).toBe(false)
  view.unmount()
})

it('从桌面切到手机时关闭浮层，手机打开抽屉后展开当前组', async () => {
  const { router, view } = await mountLayout('/categories')
  await view.get('.sidebar-module-button').trigger('click')
  expect(view.find('.sidebar-page-flyout').exists()).toBe(true)

  viewport.matches = true
  viewport.dispatchEvent(Object.assign(new window.Event('change'), { matches: true }))
  await flushPromises()
  expect(view.find('.sidebar-page-flyout').exists()).toBe(false)
  await view.get('[aria-label="打开导航"]').trigger('click')
  expect(view.classes()).toContain('is-mobile-menu-open')
  expect(view.get('#sidebar-section-products [aria-current="page"]').isVisible()).toBe(true)

  await view.get('.sidebar-module-button[aria-controls="sidebar-section-system"]').trigger('click')
  expect(view.classes()).toContain('is-mobile-menu-open')
  await view.get('#sidebar-section-system .nav-link').trigger('click')
  await flushPromises()
  expect(router.currentRoute.value.path).toBe('/roles')
  expect(view.classes()).not.toContain('is-mobile-menu-open')
  view.unmount()
})
