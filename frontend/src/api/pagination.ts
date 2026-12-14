// 只用于需要完整选项的下拉框，普通列表仍按页读取。
interface OptionPage<T> {
  results: T[]
  total_pages: number
}

/** 按后端返回的总页数依次读取，全部成功后才交给下拉框，避免中途失败时漏选。 */
export async function readAllOptions<T>(
  readPage: (page: number) => Promise<{ data: OptionPage<T> }>,
) {
  const { data: first } = await readPage(1)
  const rows = [...first.results]
  for (let page = 2; page <= first.total_pages; page += 1) {
    const { data } = await readPage(page)
    rows.push(...data.results)
  }
  return rows
}
