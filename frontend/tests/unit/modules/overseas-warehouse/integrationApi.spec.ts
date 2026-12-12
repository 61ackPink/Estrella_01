import { expect, it, vi } from 'vitest'
import {
  createIntegration, deleteIntegration, listIntegrations, readIntegration, testIntegration,
  updateIntegration, updateIntegrationCredentials,
  listIntegrationWarehouses, readIntegrationDefaultWarehouse, saveIntegrationDefaultWarehouse,
  syncIntegrationWarehouses, updateIntegrationWarehouse,
} from '@/modules/overseas-warehouse/integrationApi'

const request = vi.hoisted(() => ({
  get: vi.fn<(path: string, config?: unknown) => Promise<{ data: unknown }>>().mockResolvedValue({ data: {} }),
  post: vi.fn<(path: string, body?: unknown, config?: unknown) => Promise<{ data: unknown }>>().mockResolvedValue({ data: {} }),
  patch: vi.fn<(path: string, body: unknown) => Promise<{ data: unknown }>>().mockResolvedValue({ data: {} }),
  delete: vi.fn<(path: string) => Promise<{ data: unknown }>>().mockResolvedValue({ data: {} }),
}))
vi.mock('@/api/request', () => ({ default: request }))

it('新版操作使用新版连接 ID，并按分组发送凭据', async () => {
  const api = { app_key: 'test-key', app_secret: 'test-secret' }
  const web = { username: 'test-user', password: 'test-password' }
  await listIntegrations(2)
  await readIntegration(7)
  await createIntegration('元仓', api)
  await updateIntegration(7, { is_active: false })
  await updateIntegrationCredentials(7, { web })
  await testIntegration(7)
  await deleteIntegration(7)
  expect(request.get.mock.calls).toEqual([
    ['/integrations/connections/', { params: { page: 2, page_size: 20 } }],
    ['/integrations/connections/7/'],
  ])
  expect(request.post.mock.calls).toEqual([
    ['/integrations/connections/', { name: '元仓', provider_code: 'yc', credentials: { api } }],
    ['/integrations/connections/7/test/'],
  ])
  expect(request.patch.mock.calls).toEqual([
    ['/integrations/connections/7/', { is_active: false }],
    ['/integrations/connections/7/credentials/', { credentials: { web } }],
  ])
  expect(request.delete).toHaveBeenCalledExactlyOnceWith('/integrations/connections/7/')
})

it('新版仓库操作使用连接 ID 和本地仓库 ID', async () => {
  vi.clearAllMocks()
  await listIntegrationWarehouses(7, 2)
  await readIntegrationDefaultWarehouse(7)
  await syncIntegrationWarehouses(7)
  await updateIntegrationWarehouse(7, 12, false)
  await saveIntegrationDefaultWarehouse(7, 12)
  await saveIntegrationDefaultWarehouse(7, null)
  expect(request.get.mock.calls).toEqual([
    ['/warehouse/connections/7/warehouses/', { params: { page: 2, page_size: 20 } }],
    ['/warehouse/connections/7/defaults/'],
  ])
  expect(request.post).toHaveBeenCalledExactlyOnceWith('/warehouse/connections/7/sync/', undefined, { timeout: 120_000 })
  expect(request.patch.mock.calls).toEqual([
    ['/warehouse/connections/7/warehouses/12/', { is_enabled: false }],
    ['/warehouse/connections/7/defaults/', { default_warehouse_id: 12 }],
    ['/warehouse/connections/7/defaults/', { default_warehouse_id: null }],
  ])
})
