// 商品摘要和详情按原有场景分别显示日期、分钟或秒。
const dateOptions = {
  year: 'numeric',
  month: '2-digit',
  day: '2-digit',
} as const

const minuteOptions = {
  ...dateOptions,
  hour: '2-digit',
  minute: '2-digit',
  hour12: false,
} as const

const formatters = {
  date: new Intl.DateTimeFormat('zh-CN', dateOptions),
  minute: new Intl.DateTimeFormat('zh-CN', minuteOptions),
  second: new Intl.DateTimeFormat('zh-CN', { ...minuteOptions, second: '2-digit' }),
}

export function formatProductDate(
  value: string | null | undefined,
  precision: keyof typeof formatters,
  fallback = '—',
) {
  if (!value) return fallback

  const date = new Date(value)
  return Number.isNaN(date.getTime()) ? fallback : formatters[precision].format(date)
}
