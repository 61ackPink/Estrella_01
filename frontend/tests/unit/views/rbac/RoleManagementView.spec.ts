import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, expect, it, vi } from 'vitest'

import AppSelect from '@/components/forms/AppSelect.vue'
import { useMessage } from '@/composables/useMessage'
import { usePermissionStore } from '@/stores/permission'
import RoleManagementView from '@/views/rbac/RoleManagementView.vue'

const request = vi.hoisted(() => ({ get: vi.fn(), put: vi.fn() }))
vi.mock('@/api/request', () => ({ default: request }))
vi.mock('@/config/app', () => ({ appConfig: { apiBaseUrl: 'http://localhost' } }))

const role = {
  id: 9, name: '仓库专员', code: 'warehouse', description: '负责查库存', is_active: true,
  is_system: false, user_count: 2, created_at: '2026-01-01', updated_at: '2026-01-02',
}
const authorization = {
  page_ids: [], permission_ids: [],
  available_pages: [{
    id: 11, name: '库存查询', code: 'inventory', page_type: 'page', is_active: true, children: [],
  }],
  available_permissions: [{
    id: 21, page_id: 11, name: '查看库存', code: 'inventory.stock.view', is_active: true,
  }],
}

afterEach(() => { vi.unstubAllGlobals() })

/** 从角色列表进入弹窗，验证页面和子组件之间的实际连接。 */
async function renderRoles(roles = [role]) {
  vi.stubGlobal('matchMedia', () => ({
    matches: false, addEventListener: vi.fn(), removeEventListener: vi.fn(),
  }))
  request.get.mockReset().mockImplementation(async (path: string) => ({
    data: { data: path === '/rbac/roles/' ? { results: roles, count: roles.length, total_pages: 1 } : authorization },
  }))
  request.put.mockReset().mockResolvedValue({ data: { data: { page_ids: [11], permission_ids: [21] }, message: '已保存' } })
  const pinia = createPinia()
  usePermissionStore(pinia).permissionCodes = ['roles.view', 'roles.authorize']
  const view = mount(RoleManagementView, { global: { plugins: [pinia], stubs: { teleport: true } } })
  await flushPromises()
  return view
}

type RoleView = Awaited<ReturnType<typeof renderRoles>>

/** 从指定角色的快捷菜单打开授权弹窗，不等延迟的请求返回。 */
async function openAuthorization(view: RoleView, index = 0) {
  view.findAll('.role-card')[index]!.getComponent(AppSelect).vm.$emit('update:modelValue', 'authorize')
  await flushPromises()
}

/** 按按钮文字操作弹窗，避免依赖按钮顺序。 */
function button(view: RoleView, label: string) {
  return view.findAll('button').find((item) => item.text() === label)!
}

it('切换角色后旧授权迟到，保存时只提交新角色自己的勾选', async () => {
  const view = await renderRoles([role, { ...role, id: 10, name: '新角色' }])
  try {
    let finishOld!: (value: unknown) => void
    request.get.mockReturnValueOnce(new Promise((resolve) => { finishOld = resolve }))
    await openAuthorization(view)
    await button(view, '取消').trigger('click')
    await openAuthorization(view, 1)
    expect(view.get('.authorization-title').text()).toContain('新角色')
    finishOld({ data: { data: { ...authorization, page_ids: [11], permission_ids: [21] } } })
    await flushPromises()
    expect(view.get('.compact-page-switch button').attributes('aria-checked')).toBe('false')
    await button(view, '保存授权').trigger('click')
    expect(request.put).toHaveBeenCalledWith('/rbac/roles/10/authorization/', { page_ids: [], permission_ids: [] })
  } finally {
    view.unmount()
  }
})

it('重开同一角色后旧请求失败，不显示旧错误，也不提前启用保存', async () => {
  const view = await renderRoles()
  try {
    let failOld!: (reason: unknown) => void
    let finishNew!: (value: unknown) => void
    request.get.mockReturnValueOnce(new Promise((_, reject) => { failOld = reject }))
      .mockReturnValueOnce(new Promise((resolve) => { finishNew = resolve }))
    await openAuthorization(view)
    await button(view, '取消').trigger('click')
    await openAuthorization(view)
    failOld({ isAxiosError: true, response: { data: { message: '已关闭的请求失败' } } })
    await flushPromises()
    expect(view.text()).toContain('正在加载授权信息')
    expect(button(view, '保存授权').attributes('disabled')).toBeDefined()
    expect(useMessage().messages.value.some((item) => item.text === '已关闭的请求失败')).toBe(false)
    finishNew({ data: { data: authorization } })
    await flushPromises()
    expect(view.get('.permission-grid').text()).toContain('查看库存')
  } finally {
    view.unmount()
  }
})

it('当前角色的授权读取失败时显示错误并禁止提交', async () => {
  const view = await renderRoles()
  try {
    request.get.mockRejectedValueOnce({ isAxiosError: true, response: { data: { message: '授权清单读取失败' } } })
    await openAuthorization(view)
    expect(view.get('.authorization-state').text()).toContain('授权清单读取失败')
    expect(button(view, '保存授权').attributes('disabled')).toBeDefined()
    expect(request.put).not.toHaveBeenCalled()
  } finally {
    view.unmount()
  }
})

it('授权已保存但当前账号权限刷新失败时提示刷新页面，不再要求保存', async () => {
  const view = await renderRoles()
  try {
    const store = usePermissionStore()
    store.isRoot = true
    store.roleId = role.id
    vi.spyOn(store, 'loadAccess').mockRejectedValueOnce(new Error('刷新失败'))
    await openAuthorization(view)
    await view.get('.compact-page-switch button').trigger('click')
    await button(view, '保存授权').trigger('click')
    await flushPromises()
    expect(request.put).toHaveBeenCalledTimes(1)
    expect(view.find('.authorization').exists()).toBe(false)
    expect(useMessage().messages.value[0]?.text).toContain('授权已保存')
  } finally {
    view.unmount()
  }
})

it('保存失败保留勾选和后端提示，直接重试成功', async () => {
  const view = await renderRoles()
  try {
    request.put.mockRejectedValueOnce({ isAxiosError: true, response: { data: { message: '授权保存失败' } } })
    await openAuthorization(view)
    await view.get('.compact-page-switch button').trigger('click')
    await button(view, '保存授权').trigger('click')
    await flushPromises()
    expect(useMessage().messages.value[0]?.text).toBe('授权保存失败')
    expect(view.get('.compact-page-switch button').attributes('aria-checked')).toBe('true')
    expect(view.get('.permission-grid button').classes()).toContain('is-required')
    await button(view, '保存授权').trigger('click')
    await flushPromises()
    expect(request.put).toHaveBeenCalledTimes(2)
    expect(request.put).toHaveBeenLastCalledWith('/rbac/roles/9/authorization/', { page_ids: [11], permission_ids: [21] })
    expect(view.find('.authorization').exists()).toBe(false)
  } finally {
    view.unmount()
  }
})

it('点击角色展示资料，未授予日志权限时隐藏操作记录', async () => {
  const view = await renderRoles()
  try {
    await view.get('.role-card').trigger('click')
    expect(view.get('.role-detail').text()).toContain('负责查库存')
    expect(view.get('.role-detail').text()).not.toContain('操作记录')
    expect(request.get).not.toHaveBeenCalledWith('/rbac/roles/9/authorization/')
  } finally {
    view.unmount()
  }
})

it('授权弹窗打开后失去授权权限，保存时不会提交', async () => {
  const view = await renderRoles()
  try {
    view.findAllComponents(AppSelect).find((item) => item.props('ariaLabel') === '角色快捷操作')!
      .vm.$emit('update:modelValue', 'authorize')
    await flushPromises()
    await view.get('.compact-page-switch button').trigger('click')
    usePermissionStore().permissionCodes = ['roles.view']
    await flushPromises()
    await view.findAll('button').find((button) => button.text() === '保存授权')!.trigger('click')
    expect(request.put).not.toHaveBeenCalled()
    expect(view.find('.authorization').exists()).toBe(true)
  } finally {
    view.unmount()
  }
})

it('从快捷菜单配置权限，开放页面时锁定查看权限，取消先确认，保存提交对应的角色和权限', async () => {
  const view = await renderRoles()
  try {
    view.findAllComponents(AppSelect).find((item) => item.props('ariaLabel') === '角色快捷操作')!
      .vm.$emit('update:modelValue', 'authorize')
    await flushPromises()
    expect(request.get).toHaveBeenCalledWith('/rbac/roles/9/authorization/')
    await view.get('.compact-page-switch button').trigger('click')
    expect(view.get('.permission-grid button').attributes('disabled')).toBeDefined()
    await view.findAll('button').find((button) => button.text() === '取消')!.trigger('click')
    expect(view.text()).toContain('确定关闭角色授权？')
    expect(request.put).not.toHaveBeenCalled()
    await view.findAll('button').find((button) => button.text() === '继续编辑')!.trigger('click')
    await view.findAll('button').find((button) => button.text() === '保存授权')!.trigger('click')
    await flushPromises()
    expect(request.put).toHaveBeenCalledWith('/rbac/roles/9/authorization/', { page_ids: [11], permission_ids: [21] })
    expect(view.find('.authorization').exists()).toBe(false)
  } finally {
    view.unmount()
  }
})
