import { expect, it, vi } from 'vitest'
import {
  createIntegration, deleteIntegration, listIntegrations, readIntegration, testIntegration,
  updateIntegration, updateIntegrationCredentials,
} from '@/modules/overseas-warehouse/integrationApi'

const request = vi.hoisted(() => ({
  get: vi.fn().mockResolvedValue({ data: {} }),
  post: vi.fn().mockResolvedValue({ data: {} }),
  patch: vi.fn().mockResolvedValue({ data: {} }),
  delete: vi.fn().mockResolvedValue({ data: {} }),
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
