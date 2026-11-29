// 统一显示库存数量和读取时间，保留接口提供的精度。
export function formatInventoryQuantity(value: string | null) {
  if (value === null) return '—'
  if (/^-?0+(?:\.0+)?(?:e[+-]?\d+)?$/i.test(value)) return '0'
  // 保留接口的十进制精度，只调整可读格式。
  if (!/^-?\d+(?:\.\d+)?$/.test(value)) return value
  const [integer = '', fraction] = value.split('.')
  const group = integer.replace(/\B(?=(\d{3})+(?!\d))/g, ',')
  const decimals = fraction?.replace(/0+$/, '')
  return decimals ? `${group}.${decimals}` : group
}

const inventoryDateTime = new Intl.DateTimeFormat('zh-CN', {
  dateStyle: 'medium',
  timeStyle: 'short',
})

export function formatInventoryDateTime(value: string | null) {
  if (!value) return '—'
  const date = new Date(value)
  return Number.isNaN(date.getTime()) ? '—' : inventoryDateTime.format(date)
}
