// 生成注册限制需要的设备编号

// ============ 设备编号配置 ============
const DEVICE_ID_KEY = 'estrella_device_id'

// ============ 创建设备编号 ============
function createDeviceId() {
  return crypto.randomUUID()
}

// ============ 获取设备编号 ============
export function getDeviceId() {
  let deviceId = localStorage.getItem(DEVICE_ID_KEY)

  if (!deviceId) {
    deviceId = createDeviceId()
    localStorage.setItem(DEVICE_ID_KEY, deviceId)
  }

  return deviceId
}