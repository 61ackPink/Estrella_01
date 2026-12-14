import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, expect, it, vi } from 'vitest'

import AppSelect from '@/components/forms/AppSelect.vue'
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
async function renderRoles() {
  vi.stubGlobal('matchMedia', () => ({
    matches: false, addEventListener: vi.fn(), removeEventListener: vi.fn(),
  }))
  request.get.mockReset().mockImplementation(async (path: string) => ({
    data: { data: path === '/rbac/roles/' ? { results: [role], count: 1, total_pages: 1 } : authorization },
  }))
  request.put.mockReset().mockResolvedValue({ data: { data: { page_ids: [11], permission_ids: [21] }, message: '已保存' } })
  const pinia = createPinia()
  usePermissionStore(pinia).permissionCodes = ['roles.view', 'roles.authorize']
  const view = mount(RoleManagementView, { global: { plugins: [pinia], stubs: { teleport: true } } })
  await flushPromises()
  return view
}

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
