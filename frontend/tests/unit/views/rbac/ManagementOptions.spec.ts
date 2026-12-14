import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'

import AppSelect from '@/components/forms/AppSelect.vue'
import { usePermissionStore } from '@/stores/permission'
import PermissionManagementView from '@/views/rbac/PermissionManagementView.vue'
import UserManagementView from '@/views/user-management/UserManagementView.vue'

const request = vi.hoisted(() => ({ get: vi.fn(), patch: vi.fn() }))
vi.mock('@/api/request', () => ({ default: request }))
vi.mock('@/config/app', () => ({ appConfig: { apiBaseUrl: 'http://localhost' } }))
vi.mock('@/composables/useCurrentUser', () => ({ useCurrentUser: () => ({ currentUser: { value: { id: 1 } } }) }))

const permission = {
  id: 5, name: '查看库存', code: 'inventory.stock.view', page_id: 101, page_name: '选项101',
  description: '', is_active: true, is_system: false, role_count: 0, created_at: '2026-01-01', updated_at: '2026-01-02',
}
const user = { id: 2, username: 'tester', status: 'active', role_id: 101, is_root: false, last_login: null }
const options = Array.from({ length: 101 }, (_, index) => ({
  id: index + 1, name: '选项' + (index + 1), code: 'item_' + index, is_active: index !== 0,
}))
let failSecondPage = false

beforeEach(() => {
  failSecondPage = false
  vi.stubGlobal('matchMedia', () => ({ matches: false, addEventListener: vi.fn(), removeEventListener: vi.fn() }))
  request.patch.mockReset().mockResolvedValue({ data: { message: '已保存' } })
  request.get.mockReset().mockImplementation(async (path, { params }) => {
    if (path === '/rbac/pages/' || path === '/rbac/roles/') {
      if (failSecondPage && params.page === 2) {
        throw { isAxiosError: true, response: { data: { message: '第二页读取失败' } } }
      }
      const results = params.page === 1 ? options.slice(0, 100) : options.slice(100)
      return { data: { data: { results, total_pages: 2 } } }
    }
    const results = path === '/rbac/permissions/' ? [permission] : [user]
    return { data: { data: { results, page: 1, page_size: 20, count: 1, total_pages: 1 } } }
  })
})

afterEach(() => { vi.unstubAllGlobals() })

/** 给当前测试单独设置操作权限，两个管理页都使用真实下拉框。 */
function setup(codes: string[]) {
  const pinia = createPinia()
  usePermissionStore(pinia).permissionCodes = codes
  return { global: { plugins: [pinia], stubs: { teleport: true } } }
}

it('没有 pages.view 时不请求页面列表，编辑其他字段不提交原归属', async () => {
  const view = mount(PermissionManagementView, setup(['permissions.view', 'permissions.update', 'permissions.create']))
  try {
    await flushPromises()
    expect(request.get.mock.calls.some(([path]) => path === '/rbac/pages/')).toBe(false)
    expect(view.text()).toContain('缺少页面查看权限')
    expect(view.get('.create-button').attributes('disabled')).toBeDefined()
    view.findAllComponents(AppSelect).find((item) => item.props('ariaLabel') === '权限快捷操作')!
      .vm.$emit('update:modelValue', 'edit')
    await flushPromises()
    expect(view.get<HTMLInputElement>('#permission-page').element.value).toBe('选项101')
    await view.get('#permission-name').setValue('新的权限名称')
    await view.get('form.app-entity-form').trigger('submit')
    await flushPromises()
    expect(request.patch).toHaveBeenCalledTimes(1)
    expect(request.patch.mock.calls[0]![1].code).toBe('inventory.stock.view')
    expect(request.patch.mock.calls[0]![1]).not.toHaveProperty('page_id')
  } finally {
    view.unmount()
  }
})

it('页面第二页失败时提示重试，重试后筛选与新建可选第 101 条', async () => {
  failSecondPage = true
  const view = mount(PermissionManagementView, setup(['permissions.view', 'pages.view', 'permissions.create']))
  try {
    await flushPromises()
    expect(view.text()).toContain('第二页读取失败')
    expect(view.get('.create-button').attributes('disabled')).toBeDefined()
    failSecondPage = false
    await view.findAll('button').find((b) => b.text() === '重新加载所属页面')!.trigger('click')
    await flushPromises()
    expect(request.get).toHaveBeenCalledWith('/rbac/pages/', { params: { page_type: 'page', page: 2, page_size: 100 } })
    const filter = view.findAllComponents(AppSelect).find((item) => item.props('ariaLabel') === '所属页面')!
    expect(filter.props('options')).toHaveLength(102)
    await view.get('.create-button').trigger('click')
    const field = view.findAllComponents(AppSelect).find((item) => item.props('controlId') === 'permission-page')!
    expect(field.props('options').at(-1)?.value).toBe('101')
  } finally {
    view.unmount()
  }
})

it('收回页面查看权限后清除原来的所属页面筛选，不再请求页面清单', async () => {
  const view = mount(PermissionManagementView, setup(['permissions.view', 'pages.view']))
  try {
    await flushPromises()
    const filter = view.findAllComponents(AppSelect).find((item) => item.props('ariaLabel') === '所属页面')!
    filter.vm.$emit('update:modelValue', '101')
    await flushPromises()
    expect(request.get).toHaveBeenLastCalledWith('/rbac/permissions/', { params: expect.objectContaining({ page_id: 101 }) })
    request.get.mockClear()
    usePermissionStore().permissionCodes = ['permissions.view']
    await flushPromises()
    expect(view.text()).toContain('缺少页面查看权限')
    expect(request.get).toHaveBeenCalledTimes(1)
    expect(request.get).toHaveBeenCalledWith('/rbac/permissions/', { params: expect.objectContaining({ page_id: undefined }) })
  } finally {
    view.unmount()
  }
})

it('没有角色查看权限时不提供分配入口，也不请求角色清单', async () => {
  const view = mount(UserManagementView, setup(['users.view', 'users.update']))
  try {
    await flushPromises()
    const actions = view.findAllComponents(AppSelect).find((item) => item.props('ariaLabel') === '用户快捷操作')!
    expect(actions.props('options').some((item) => item.value === 'assign-role')).toBe(false)
    actions.vm.$emit('update:modelValue', 'assign-role')
    await flushPromises()
    expect(request.get.mock.calls.some(([path]) => path === '/rbac/roles/')).toBe(false)
    expect(view.find('#role-assignment-form').exists()).toBe(false)
  } finally {
    view.unmount()
  }
})

it('角色读取失败禁止提交，重试后保留停用标记和第 101 个角色', async () => {
  failSecondPage = true
  const view = mount(UserManagementView, setup(['users.view', 'users.update', 'roles.view']))
  try {
    await flushPromises()
    view.findAllComponents(AppSelect).find((item) => item.props('ariaLabel') === '用户快捷操作')!
      .vm.$emit('update:modelValue', 'assign-role')
    await flushPromises()
    expect(view.text()).toContain('第二页读取失败')
    await view.get('#role-assignment-form').trigger('submit')
    expect(request.patch).not.toHaveBeenCalled()
    failSecondPage = false
    await view.get('.role-error button').trigger('click')
    await flushPromises()
    expect(request.get).toHaveBeenCalledWith('/rbac/roles/', { params: { page: 2, page_size: 100 } })
    const select = view.findAllComponents(AppSelect).find((item) => item.props('ariaLabel') === '选择用户角色')!
    expect(select.props('options')).toHaveLength(102)
    expect(select.props('options')[1]?.disabled).toBe(true)
    expect(select.props('options').at(-1)?.value).toBe('101')
    expect(select.props('modelValue')).toBe('101')
    usePermissionStore().permissionCodes = ['users.view', 'users.update']
    await flushPromises()
    expect(view.find('#role-assignment-form').exists()).toBe(false)
  } finally {
    view.unmount()
  }
})
