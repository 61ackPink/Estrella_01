<script setup lang="ts">
// 后台页面共用的侧边栏、顶部栏和内容区域

import { computed, nextTick, onMounted, onUnmounted, ref, watch } from 'vue'
import {
  RouterView,
  useRoute,
  useRouter,
} from 'vue-router'

import { useCurrentUser } from '@/composables/useCurrentUser'
import { resolveBootstrapIcon } from '@/config/icons'
import { useMessage } from '@/composables/useMessage'

import { logout } from '@/modules/auth/api'
import { clearTokens } from '@/modules/auth/token'
import type { PageNode } from '@/modules/rbac/types'
import { usePermissionStore } from '@/stores/permission'

interface MenuItem {
  label: string
  icon: string
  code?: string
  path?: string
  count?: number
}

interface MenuSection {
  code: string
  label: string
  icon: string
  isDirectory: boolean
  items: MenuItem[]
}

// ============ 后台菜单 ============
const workspaceMenus: MenuItem[] = [
  { label: '仪表盘', icon: 'bi-grid', path: '/admin' },
]

// ============ 布局状态 ============
const SIDEBAR_KEY = 'estrella_sidebar_collapsed'
const MOBILE_VIEWPORT_QUERY = '(max-width: 820px)'
const isSidebarCollapsed = ref(false)
const isMobileViewport = ref(false)
const isMobileMenuOpen = ref(false)
const expandedMobileSections = ref(new Set<string>())
const openDesktopCode = ref<string | null>(null)
const desktopFlyout = ref<HTMLElement | null>(null)
const flyoutPosition = ref<{ top: number; left: number } | null>(null)
let desktopAnchor: HTMLButtonElement | null = null
const isAccountMenuOpen = ref(false)
const accountArea = ref<HTMLElement | null>(null)
const activeMenu = ref('仪表盘')
const failedAvatarUrl = ref('')

const message = useMessage()
const permissionStore = usePermissionStore()
const route = useRoute()
const router = useRouter()
const accessError = computed(() => typeof route.meta.accessError === 'string' ? route.meta.accessError : '')
const retryingAccess = ref(false)

/** 强制重新走一次原地址的路由守卫，权限恢复后仍要检查页面和操作权限。 */
async function retryAccess() {
  if (retryingAccess.value) return
  retryingAccess.value = true
  try {
    await router.replace({ path: route.path, query: route.query, hash: route.hash, force: true })
  } finally {
    retryingAccess.value = false
  }
}

const {
  currentUser,
  clearCurrentUser,
} = useCurrentUser()

const isLoggingOut = ref(false)
let mobileViewportQuery: MediaQueryList | null = null

function resolveMenuIcon(icon: string) {
  return resolveBootstrapIcon(icon)
}

function collectPageMenus(nodes: PageNode[]): MenuItem[] {
  return [...nodes]
    .sort((first, second) => first.sort_order - second.sort_order)
    .flatMap((page) => {
      if (page.page_type === 'directory') {
        return collectPageMenus(page.children)
      }

      return [{
        label: page.name,
        icon: resolveMenuIcon(page.icon),
        code: page.code,
        path: page.route_path,
      }]
    })
}

const systemMenuSections = computed<MenuSection[]>(() => {
  return [...permissionStore.pages]
    .sort((first, second) => first.sort_order - second.sort_order)
    .map((page) => ({
      code: page.code,
      label: page.name,
      icon: resolveBootstrapIcon(page.icon === 'product' ? 'bi-boxes' : page.icon, 'bi-folder'),
      isDirectory: page.page_type === 'directory',
      items: page.page_type === 'directory'
        ? collectPageMenus(page.children)
        : collectPageMenus([page]),
    }))
    .filter((section) => section.items.length > 0)
})

const displayName = computed(() => {
  return currentUser.value?.nickname || currentUser.value?.username || 'Estrella 用户'
})

const roleName = computed(() => {
  if (permissionStore.isRoot || currentUser.value?.is_root) return '超级管理员'
  if (permissionStore.roleName) return permissionStore.roleName
  if (currentUser.value?.role_id) return '系统用户'
  return '普通用户'
})

const avatarText = computed(() => {
  return displayName.value.trim().slice(0, 2).toUpperCase() || 'ES'
})

const accountAvatarUrl = computed(() => {
  const avatar = currentUser.value?.avatar || ''

  return avatar === failedAvatarUrl.value ? '' : avatar
})

watch(
  () => currentUser.value?.avatar,
  () => {
    failedAvatarUrl.value = ''
  },
)

// ============ 顶部当前页面 ============
const workspaceTitle = computed(() => {
  return typeof route.meta.pageTitle === 'string'
    ? route.meta.pageTitle
    : activeMenu.value
})

const workspaceIcon = computed(() => {
  if (route.name === 'dashboard') return 'bi-speedometer2'
  if (route.name === 'profile') return 'bi-person'
  if (typeof route.meta.pageIcon === 'string') {
    return resolveMenuIcon(route.meta.pageIcon)
  }
  return 'bi-grid'
})

const isProfilePage = computed(() => route.name === 'profile')

function isMenuActive(item: MenuItem) {
  if (item.code && route.meta.pageCode === item.code) {
    return true
  }

  if (item.path) {
    return route.path === item.path
  }

  return !isProfilePage.value && activeMenu.value === item.label
}

const activeSectionCode = computed(() => systemMenuSections.value.find((section) => (
  section.isDirectory && section.items.some(isMenuActive)
))?.code)
const desktopSection = computed(() => permissionStore.isLoaded
  ? systemMenuSections.value.find((section) => section.isDirectory && section.code === openDesktopCode.value)
  : undefined)

watch([() => route.path, activeSectionCode], ([, code]) => {
  // 直接打开页面或前进后退时，打开手机抽屉就能找到当前页。
  if (code) expandedMobileSections.value.add(code)
  closeDesktopFlyout()
}, { immediate: true })

// ============ 侧边栏操作 ============
/** 按实际浮层大小对齐模块按钮，靠近视口边缘时把菜单留在屏幕内。 */
function positionDesktopFlyout() {
  if (!desktopAnchor || !desktopFlyout.value) return
  const edge = 8
  const anchor = desktopAnchor.getBoundingClientRect()
  const menu = desktopFlyout.value.getBoundingClientRect()
  flyoutPosition.value = {
    top: Math.max(edge, Math.min(anchor.top, window.innerHeight - menu.height - edge)),
    left: Math.max(edge, Math.min(anchor.right + edge, window.innerWidth - menu.width - edge)),
  }
}

/** 清除已打开的桌面浮层，按 Esc 时可把键盘焦点还给模块按钮。 */
function closeDesktopFlyout(restoreFocus = false) {
  if (restoreFocus) desktopAnchor?.focus()
  desktopAnchor = null
  openDesktopCode.value = null
  flyoutPosition.value = null
}

/** 手机在抽屉内展开分组，电脑在当前模块按钮旁边打开页面菜单。 */
async function toggleSection(code: string, event: MouseEvent) {
  if (isMobileViewport.value) {
    const sections = expandedMobileSections.value
    if (sections.has(code)) sections.delete(code)
    else sections.add(code)
    return
  }
  if (openDesktopCode.value === code) {
    closeDesktopFlyout()
    return
  }

  desktopAnchor = event.currentTarget as HTMLButtonElement
  openDesktopCode.value = code
  flyoutPosition.value = null
  // 等菜单内容出来再测量，新模块的页面数量可能不同。
  await nextTick()
  if (openDesktopCode.value !== code) return
  positionDesktopFlyout()
  if (event.detail === 0) {
    // 键盘打开分组后，下一步就可以直接在浮层里选择页面。
    await nextTick()
    if (openDesktopCode.value === code) desktopFlyout.value?.querySelector('button')?.focus()
  }
}

/** 收窄或展开桌面侧栏时先关闭浮层，避免沿用原来按钮的位置。 */
function toggleSidebar() {
  closeDesktopFlyout()
  isSidebarCollapsed.value = !isSidebarCollapsed.value
  localStorage.setItem(SIDEBAR_KEY, String(isSidebarCollapsed.value))
}

/** 打开手机抽屉时把当前页面所在分组展开。 */
function toggleMobileMenu() {
  isMobileMenuOpen.value = !isMobileMenuOpen.value
  if (isMobileMenuOpen.value && activeSectionCode.value) expandedMobileSections.value.add(activeSectionCode.value)
  isAccountMenuOpen.value = false
}

function closeMobileMenu() {
  isMobileMenuOpen.value = false
}

/** 跨过响应式断点时关闭另一端的导航浮层。 */
function handleMobileViewportChange(event: MediaQueryListEvent) {
  isMobileViewport.value = event.matches
  if (event.matches) closeDesktopFlyout()
  else closeMobileMenu()
}

/** 选中页面后清理导航浮层，再走原有路由。 */
async function selectMenu(item: MenuItem) {
  activeMenu.value = item.label
  closeMobileMenu()
  closeDesktopFlyout()

  if (item.path) {
    await router.push(item.path)
    return
  }

  if (item.label !== '仪表盘') {
    message.info(`${item.label}页面还没接入`)
  }
}

// ============ 账号菜单操作 ============
function toggleAccountMenu() {
  isAccountMenuOpen.value = !isAccountMenuOpen.value
}

// ============ 打开个人资料 ============
async function openProfile() {
  isAccountMenuOpen.value = false

  await router.push({
    name: 'profile',
  })
}

/** Esc 关闭侧栏浮层、手机抽屉和账号菜单。 */
function handleEscape(event: KeyboardEvent) {
  if (event.key !== 'Escape') return

  isMobileMenuOpen.value = false
  isAccountMenuOpen.value = false
  closeDesktopFlyout(true)
}

/** 点击浮层和触发按钮以外的区域时关闭对应菜单。 */
function handleOutsideMenuClick(event: PointerEvent) {
  const target = event.target as Node | null
  if (isAccountMenuOpen.value && !accountArea.value?.contains(target)) {
    isAccountMenuOpen.value = false
  }
  if (desktopAnchor && !desktopAnchor.contains(target) && !desktopFlyout.value?.contains(target)) {
    closeDesktopFlyout()
  }
}

function handleAvatarError() {
  failedAvatarUrl.value = currentUser.value?.avatar || ''
}

// ============ 退出登录 ============
async function handleLogout() {
  if (isLoggingOut.value) return

  isLoggingOut.value = true
  isAccountMenuOpen.value = false

  let logoutSucceeded = true

  try {
    await logout()
  } catch {
    logoutSucceeded = false
  } finally {
    // 即使后端暂时没有响应，也要退出当前浏览器的登录状态。
    clearTokens()
    clearCurrentUser()
    permissionStore.clearAccess()

    await router.replace({
      name: 'login',
    })

    isLoggingOut.value = false
  }

  if (logoutSucceeded) {
    message.success('已退出登录')
  } else {
    message.warning('本地登录已退出，但服务器暂时没有响应')
  }
}

onMounted(() => {
  isSidebarCollapsed.value = localStorage.getItem(SIDEBAR_KEY) === 'true'
  mobileViewportQuery = window.matchMedia(MOBILE_VIEWPORT_QUERY)
  isMobileViewport.value = mobileViewportQuery.matches
  mobileViewportQuery.addEventListener('change', handleMobileViewportChange)
  window.addEventListener('keydown', handleEscape)
  window.addEventListener('resize', positionDesktopFlyout)
  document.addEventListener('pointerdown', handleOutsideMenuClick)
})

onUnmounted(() => {
  mobileViewportQuery?.removeEventListener('change', handleMobileViewportChange)
  window.removeEventListener('keydown', handleEscape)
  window.removeEventListener('resize', positionDesktopFlyout)
  document.removeEventListener('pointerdown', handleOutsideMenuClick)
})
</script>

<template>
  <div class="admin-layout" :class="{
    'is-sidebar-collapsed': isSidebarCollapsed,
    'is-mobile-menu-open': isMobileMenuOpen,
  }">
    <!-- ============ 后台左侧菜单 ============ -->
    <aside class="admin-sidebar" aria-label="主导航" :inert="isMobileViewport && !isMobileMenuOpen">
      <div class="brand">
        <span class="brand-mark" aria-hidden="true">
          <i class="bi bi-stars"></i>
        </span>
        <span class="brand-name">Estrella</span>
      </div>

      <div class="sidebar-navigation" @scroll.passive="closeDesktopFlyout()">
        <span class="nav-label">工作空间</span>
        <nav aria-label="工作空间">
          <ul class="nav-list">
            <li v-for="item in workspaceMenus" :key="item.label">
              <button class="nav-link app-navigation-item" :class="{ 'is-active': isMenuActive(item) }" type="button"
                :aria-current="isMenuActive(item) ? 'page' : undefined"
                :title="isSidebarCollapsed ? item.label : undefined" @click="selectMenu(item)">
                <i class="bi nav-icon" :class="item.icon" aria-hidden="true"></i>
                <span class="nav-text">{{ item.label }}</span>
                <span v-if="item.count" class="nav-count">{{ item.count }}</span>
              </button>
            </li>
          </ul>
        </nav>

        <template v-if="permissionStore.isLoaded">
          <div v-for="section in systemMenuSections" :key="section.code" class="sidebar-module">
            <button v-if="section.isDirectory" class="nav-link sidebar-module-button app-navigation-item" type="button"
              :class="{ 'is-active': !isMobileViewport && (desktopSection?.code ?? activeSectionCode) === section.code }"
              :aria-expanded="isMobileViewport ? expandedMobileSections.has(section.code) : desktopSection?.code === section.code"
              :aria-controls="isMobileViewport ? `sidebar-section-${section.code}` : desktopSection?.code === section.code ? 'sidebar-page-flyout' : undefined"
              :title="isSidebarCollapsed ? section.label : undefined" @click="toggleSection(section.code, $event)">
              <i class="bi nav-icon" :class="section.icon" aria-hidden="true"></i>
              <span class="nav-text">{{ section.label }}</span>
              <i class="bi bi-chevron-right sidebar-module-chevron" aria-hidden="true"></i>
            </button>

            <nav v-if="!section.isDirectory || isMobileViewport"
              v-show="!section.isDirectory || expandedMobileSections.has(section.code)"
              :id="`sidebar-section-${section.code}`" :class="{ 'sidebar-mobile-submenu': section.isDirectory }"
              :aria-label="section.label">
              <ul class="nav-list">
                <li v-for="item in section.items" :key="item.code || item.label">
                  <button class="nav-link app-navigation-item" :class="{ 'is-active': isMenuActive(item) }" type="button"
                    :aria-current="isMenuActive(item) ? 'page' : undefined"
                    :title="isSidebarCollapsed ? item.label : undefined" @click="selectMenu(item)">
                    <i class="bi nav-icon" :class="item.icon" aria-hidden="true"></i>
                    <span class="nav-text">{{ item.label }}</span>
                  </button>
                </li>
              </ul>
            </nav>
          </div>
        </template>
      </div>

      <div class="sidebar-bottom">
        <span class="sidebar-version">Estrella · 内部系统</span>
        <button class="sidebar-collapse" type="button" :aria-label="isSidebarCollapsed ? '展开侧边栏' : '折叠侧边栏'"
          :aria-expanded="!isSidebarCollapsed" @click="toggleSidebar">
          <i class="bi" :class="isSidebarCollapsed ? 'bi-chevron-right' : 'bi-chevron-left'" aria-hidden="true"></i>
        </button>
      </div>
    </aside>

    <nav v-if="desktopSection && !isMobileViewport" id="sidebar-page-flyout" ref="desktopFlyout"
      class="sidebar-page-flyout" :aria-label="desktopSection.label"
      :style="flyoutPosition ? { top: `${flyoutPosition.top}px`, left: `${flyoutPosition.left}px` } : { visibility: 'hidden' }">
      <ul class="nav-list">
        <li v-for="item in desktopSection.items" :key="item.code || item.label">
          <button class="nav-link app-navigation-item" :class="{ 'is-active': isMenuActive(item) }" type="button"
            :aria-current="isMenuActive(item) ? 'page' : undefined" @click="selectMenu(item)">
            <i class="bi nav-icon" :class="item.icon" aria-hidden="true"></i>
            <span>{{ item.label }}</span>
          </button>
        </li>
      </ul>
    </nav>

    <!-- ============ 后台右侧区域 ============ -->
    <div class="admin-main">
      <header class="workspace-bar">
        <button class="mobile-menu-button" type="button" :aria-label="isMobileMenuOpen ? '关闭导航' : '打开导航'"
          :aria-expanded="isMobileMenuOpen" @click="toggleMobileMenu">
          <i class="bi bi-list" aria-hidden="true"></i>
        </button>

        <div class="tab-strip" aria-label="已打开页面">
          <div class="workspace-tab is-active">
            <i class="bi" :class="workspaceIcon" aria-hidden="true"></i>
            <span>{{ workspaceTitle }}</span>
          </div>
        </div>

        <div ref="accountArea" class="account-area">
          <button class="account-button" type="button" aria-haspopup="menu" :aria-expanded="isAccountMenuOpen"
            @click="toggleAccountMenu">
            <img v-if="accountAvatarUrl" class="account-avatar account-avatar-image" :src="accountAvatarUrl"
              alt="当前用户头像" @error="handleAvatarError" />
            <span v-else class="account-avatar">{{ avatarText }}</span>
            <span class="account-copy">
              <span class="account-name">{{ displayName }}</span>
              <span class="account-role">{{ roleName }}</span>
            </span>
            <i class="bi bi-chevron-down account-chevron" :class="{ 'is-open': isAccountMenuOpen }"
              aria-hidden="true"></i>
          </button>

          <div v-if="isAccountMenuOpen" class="account-menu" role="menu">
            <button type="button" role="menuitem" @click="openProfile">
              <i class="bi bi-person" aria-hidden="true"></i>
              个人资料
            </button>
            <button type="button" role="menuitem" :disabled="isLoggingOut" @click="handleLogout">
              <i class="bi" :class="isLoggingOut
                ? 'bi-arrow-repeat logout-loading'
                : 'bi-box-arrow-right'
                " aria-hidden="true"></i>

              {{ isLoggingOut ? '正在退出' : '退出登录' }}
            </button>
          </div>
        </div>
      </header>

      <!-- ============ 后台页面内容 ============ -->
      <main class="admin-content">
        <AppDataState v-if="accessError" :variant="retryingAccess ? 'loading' : 'error'"
          :icon="retryingAccess ? 'bi bi-arrow-repeat' : 'bi bi-exclamation-circle'"
          :title="retryingAccess ? '正在重新加载权限' : '菜单和权限加载失败'"
          :description="retryingAccess ? '' : accessError" :action-text="retryingAccess ? '' : '重新加载'"
          @action="retryAccess" />
        <RouterView v-else v-slot="{ Component }">
          <Transition name="app-fade-slide" mode="out-in">
            <component :is="Component" :key="String(route.name)" />
          </Transition>
        </RouterView>
      </main>
    </div>

    <button v-if="isMobileMenuOpen" class="mobile-overlay" type="button" aria-label="关闭导航"
      @click="closeMobileMenu"></button>
  </div>
</template>

<style scoped>
/* ============ 后台整体布局 ============ */
.admin-layout {
  --admin-page-min-height: calc(100dvh - 114px);
  --admin-sidebar-width: 208px;

  display: grid;
  grid-template-columns: 208px minmax(0, 1fr);
  min-width: 320px;
  height: 100vh;
  height: 100dvh;
  min-height: 0;
  overflow: hidden;
  color: var(--color-text);
  background: var(--color-page-background);
  font-size: 14px;
  line-height: 1.6;
  transition: grid-template-columns 300ms ease-in-out;
}

.admin-layout.is-sidebar-collapsed {
  --admin-sidebar-width: 76px;

  grid-template-columns: 76px minmax(0, 1fr);
}

button {
  font: inherit;
}

/* ============ 左侧菜单样式 ============ */
.admin-sidebar {
  position: sticky;
  top: 0;
  z-index: 30;
  display: flex;
  height: 100vh;
  height: 100dvh;
  flex-direction: column;
  padding: var(--space-5) var(--space-3);
  overflow: hidden;
  background: var(--color-surface);
  box-shadow: var(--shadow-card);
  transition:
    padding 300ms ease-in-out,
    transform 300ms ease-in-out;
}

.brand {
  display: flex;
  flex-shrink: 0;
  align-items: center;
  min-height: 42px;
  gap: var(--space-3);
  padding: 0 var(--space-2) var(--space-6);
  overflow: hidden;
  color: var(--color-heading);
  font-size: var(--font-size-title);
  font-weight: 700;
  letter-spacing: 0.025em;
}

.brand-mark {
  display: grid;
  flex: 0 0 auto;
  width: 42px;
  height: 42px;
  border-radius: var(--radius-control);
  color: var(--color-primary);
  background: var(--color-surface);
  box-shadow: var(--shadow-card);
  place-items: center;
}

.brand-mark i {
  font-size: 22px;
  line-height: 1;
}

.brand-name,
.nav-text {
  max-width: 132px;
  overflow: hidden;
  opacity: 1;
  white-space: nowrap;
  transition:
    max-width 260ms ease-in-out,
    opacity 180ms ease-in-out,
    transform 260ms ease-in-out;
}

.sidebar-navigation {
  display: flex;
  min-height: 0;
  flex-direction: column;
  gap: var(--space-1);
  overflow-y: auto;
  overscroll-behavior: contain;
  scrollbar-width: thin;
}

.sidebar-navigation > * {
  flex-shrink: 0;
}

.nav-label {
  max-height: 24px;
  margin: 10px 12px 8px;
  overflow: hidden;
  color: var(--color-text-muted);
  font-size: var(--font-size-caption);
  opacity: 1;
  white-space: nowrap;
  transition:
    max-height 240ms ease-in-out,
    margin 240ms ease-in-out,
    opacity 160ms ease-in-out;
}

.nav-list {
  display: grid;
  gap: var(--space-1);
  margin: 0;
  padding: 0;
  list-style: none;
}

.nav-link {
  display: flex;
  align-items: center;
  width: 100%;
  min-height: var(--navigation-item-height);
  gap: var(--navigation-item-gap);
  padding: var(--space-2) var(--space-3);
  overflow: hidden;
  border: 1px solid transparent;
  border-radius: var(--radius-control);
  color: var(--color-text);
  background: transparent;
  cursor: pointer;
  font-size: var(--font-size-body);
  font-weight: 600;
  text-align: left;
  transition:
    color 180ms ease-in-out,
    border-color 180ms ease-in-out,
    background-color 180ms ease-in-out,
    box-shadow 180ms ease-in-out,
    gap 300ms ease-in-out,
    padding 300ms ease-in-out;
}

.nav-icon {
  flex: 0 0 auto;
  width: 20px;
  font-size: 19px;
  line-height: 1;
  text-align: center;
}

.nav-link:hover:not(.is-active) {
  color: var(--color-primary);
  border-color: rgb(99 102 241 / 8%);
  background: var(--color-navigation-hover-background);
}

.nav-link.is-active {
  color: var(--color-primary);
  border-color: var(--color-navigation-active-border);
  background: var(--color-navigation-active-background);
  box-shadow: inset 3px 0 0 var(--color-navigation-active-marker), var(--shadow-navigation-active);
}

.nav-link:active {
  background: var(--color-primary-soft);
}

.sidebar-module-chevron {
  flex-shrink: 0;
  margin-inline-start: auto;
  font-size: var(--font-size-caption);
  transition: transform 160ms ease;
}

.sidebar-mobile-submenu {
  margin-top: var(--space-1);
  padding-inline-start: var(--space-4);
}

/* 页面菜单独立覆盖在内容区上方，打开时页面和左栏的宽度都不改变。 */
.sidebar-page-flyout {
  position: fixed;
  z-index: 31;
  width: 224px;
  max-height: calc(100dvh - var(--space-4));
  padding: var(--space-2);
  overflow-y: auto;
  overscroll-behavior: contain;
  border: 1px solid var(--color-border);
  border-radius: var(--radius-card);
  background: var(--color-surface);
  box-shadow: var(--shadow-dropdown);
  scrollbar-width: thin;
}

.nav-count {
  min-width: 22px;
  margin-left: auto;
  padding: 1px 7px;
  border-radius: 9999px;
  color: #9a6410;
  background: rgb(245 158 11 / 13%);
  font-size: 12px;
  text-align: center;
}

.sidebar-bottom {
  display: flex;
  flex-shrink: 0;
  align-items: center;
  flex-direction: column;
  gap: 8px;
  margin-top: auto;
  padding-top: 20px;
}

.sidebar-version {
  max-height: 38px;
  padding: 10px 12px;
  overflow: hidden;
  color: #9aa1af;
  font-size: 12px;
  opacity: 1;
  text-align: center;
  white-space: nowrap;
}

.sidebar-collapse {
  display: grid;
  width: 44px;
  height: 44px;
  border: 0;
  border: 1px solid transparent;
  border-radius: var(--radius-control);
  color: var(--color-primary);
  background: rgb(99 102 241 / 9%);
  box-shadow: var(--shadow-card);
  cursor: pointer;
  place-items: center;
  transition:
    background 200ms ease-in-out,
    box-shadow 200ms ease-in-out,
    border-color 180ms ease-in-out;
}

.sidebar-collapse:hover {
  background: rgb(99 102 241 / 13%);
  border-color: var(--color-hover-border);
  box-shadow: var(--shadow-card-hover);
}

/* ============ 折叠菜单样式 ============ */
.is-sidebar-collapsed .admin-sidebar {
  padding-inline: 10px;
}

.is-sidebar-collapsed .brand {
  justify-content: center;
  gap: 0;
  padding-inline: 0;
}

.is-sidebar-collapsed .brand-name,
.is-sidebar-collapsed .nav-text {
  max-width: 0;
  opacity: 0;
  transform: translateX(-8px);
}

.is-sidebar-collapsed .nav-label,
.is-sidebar-collapsed .sidebar-version {
  max-height: 0;
  margin-block: 0;
  padding-block: 0;
  opacity: 0;
  pointer-events: none;
}

.is-sidebar-collapsed .admin-sidebar .nav-link {
  justify-content: center;
  gap: 0;
  padding-inline: 0;
}

.is-sidebar-collapsed .nav-count {
  display: none;
}

@media (width > 820px) {
  .is-sidebar-collapsed .sidebar-module-chevron {
    display: none;
  }
}

/* ============ 顶部工作区样式 ============ */
.admin-main {
  height: 100vh;
  height: 100dvh;
  min-width: 0;
  min-height: 0;
  overflow: hidden;
}

.workspace-bar {
  position: sticky;
  top: 0;
  z-index: 15;
  display: flex;
  align-items: center;
  justify-content: space-between;
  min-height: 62px;
  gap: var(--space-4);
  padding: var(--space-2) var(--space-5);
  background: rgb(255 255 255 / 94%);
  border-bottom: 1px solid rgb(226 232 240 / 72%);
  box-shadow: var(--shadow-card);
  backdrop-filter: blur(12px);
}

.tab-strip {
  display: flex;
  align-items: center;
  min-width: 0;
  gap: 7px;
}

.workspace-tab {
  display: inline-flex;
  align-items: center;
  min-height: 42px;
  gap: var(--space-2);
  padding: var(--space-2) var(--space-3);
  border-radius: var(--radius-control);
  color: var(--color-primary);
  background: rgb(99 102 241 / 10%);
  box-shadow: var(--shadow-navigation-active);
  font-weight: 600;
}

.mobile-menu-button {
  display: none;
  width: 44px;
  height: 44px;
  border: 0;
  border-radius: var(--radius-control);
  color: #596274;
  background: var(--color-surface);
  box-shadow: var(--shadow-card);
  cursor: pointer;
  place-items: center;
}

.mobile-menu-button i {
  font-size: 24px;
  line-height: 1;
}

/* ============ 顶部账号菜单 ============ */
.account-area {
  position: relative;
  flex: 0 0 auto;
}

.account-button {
  display: flex;
  align-items: center;
  min-height: 44px;
  gap: var(--space-2);
  padding: 5px var(--space-2) 5px 6px;
  border: 1px solid transparent;
  border-radius: var(--radius-control);
  color: var(--color-text);
  background: #f7f8fc;
  cursor: pointer;
  transition:
    border-color 180ms ease-in-out,
    box-shadow 180ms ease-in-out;
}

.account-button:hover {
  border-color: var(--color-hover-border);
  box-shadow: var(--shadow-card-hover);
}

.account-avatar {
  display: grid;
  flex: 0 0 auto;
  width: 34px;
  height: 34px;
  border-radius: 9999px;
  color: var(--color-primary);
  background: rgb(99 102 241 / 12%);
  font-size: 13px;
  font-weight: 700;
  place-items: center;
}

.account-avatar-image {
  display: block;
  object-fit: cover;
}

.account-copy {
  min-width: 0;
  text-align: left;
}

.account-name,
.account-role {
  display: block;
  max-width: 130px;
  overflow: hidden;
  line-height: 1.25;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.account-name {
  color: var(--color-heading);
  font-size: var(--font-size-body);
  font-weight: 700;
}

.account-role {
  color: var(--color-text-muted);
  font-size: var(--font-size-caption);
}

.account-chevron {
  color: #8a92a2;
  font-size: 13px;
  transition: transform 200ms ease-in-out;
}

.account-chevron.is-open {
  transform: rotate(180deg);
}

.account-menu {
  position: absolute;
  top: calc(100% + 9px);
  right: 0;
  display: grid;
  width: 168px;
  gap: var(--space-1);
  padding: var(--space-2);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-control);
  background: var(--color-surface);
  box-shadow: var(--shadow-dropdown);
}

.account-menu button {
  display: flex;
  align-items: center;
  min-height: 40px;
  gap: var(--space-2);
  padding: var(--space-2) var(--space-3);
  border: 0;
  border-radius: var(--radius-small);
  color: #596274;
  background: transparent;
  cursor: pointer;
  text-align: left;
}

.account-menu button:hover {
  color: var(--color-primary);
  background: rgb(99 102 241 / 8%);
}

.account-menu button:disabled {
  cursor: wait;
  opacity: 0.65;
}

.logout-loading {
  animation: logout-rotate 800ms linear infinite;
}

@keyframes logout-rotate {
  to {
    transform: rotate(360deg);
  }
}

/* ============ 后台内容区域 ============ */
.admin-content {
  height: calc(100dvh - 62px);
  min-height: 0;
  padding: var(--space-5) var(--space-5) var(--space-8);
  overflow-y: auto;
  overscroll-behavior: contain;
}

.mobile-overlay {
  position: fixed;
  z-index: 25;
  inset: 0;
  border: 0;
  background: rgb(31 41 55 / 22%);
}

button:focus-visible {
  outline: none;
  box-shadow: 0 0 0 5px rgb(99 102 241 / 17%);
}

/* ============ 手机和平板样式 ============ */
@media (max-width: 820px) {

  .admin-layout,
  .admin-layout.is-sidebar-collapsed {
    --admin-page-min-height: calc(100dvh - 100px);
    --admin-sidebar-width: 0px;

    display: block;
  }

  .admin-sidebar,
  .is-sidebar-collapsed .admin-sidebar {
    position: fixed;
    left: 0;
    width: min(78vw, 280px);
    padding: 20px 12px;
    box-shadow: 18px 0 42px rgb(31 41 55 / 16%);
    transform: translateX(-105%);
  }

  .is-mobile-menu-open .admin-sidebar {
    transform: translateX(0);
  }

  .is-sidebar-collapsed .brand {
    justify-content: flex-start;
    gap: 12px;
    padding: 0 10px 24px;
  }

  .is-sidebar-collapsed .brand-name,
  .is-sidebar-collapsed .nav-text {
    max-width: 132px;
    opacity: 1;
    transform: none;
  }

  .is-sidebar-collapsed .nav-label,
  .is-sidebar-collapsed .sidebar-version {
    max-height: 38px;
    opacity: 1;
    pointer-events: auto;
  }

  .is-sidebar-collapsed .nav-label {
    margin: 10px 12px 8px;
  }

  .is-sidebar-collapsed .sidebar-version {
    padding: 10px 12px;
  }

  .is-sidebar-collapsed .admin-sidebar .nav-link {
    justify-content: flex-start;
    gap: 12px;
    padding: 10px 13px;
  }

  .sidebar-collapse {
    display: none;
  }

  .sidebar-module-button[aria-expanded='true'] .sidebar-module-chevron {
    transform: rotate(90deg);
  }

  .workspace-bar {
    min-height: 60px;
    padding: 8px 14px;
  }

  .mobile-menu-button {
    display: grid;
  }

  .tab-strip {
    display: none;
  }

  .account-copy,
  .account-chevron {
    display: none;
  }

  .account-button {
    padding: 5px;
    border-radius: 50%;
  }

  .admin-content {
    height: calc(100dvh - 60px);
    min-height: 0;
    padding: var(--space-4) var(--space-3) var(--space-6);
  }
}

@media (max-width: 380px) {
  .workspace-bar {
    padding-inline: 10px;
  }

  .admin-content {
    padding-inline: 10px;
  }
}

@media (prefers-reduced-motion: reduce) {

  *,
  *::before,
  *::after {
    transition-duration: 0.01ms !important;
    animation-duration: 0.01ms !important;
  }
}
</style>
