// @vitest-environment jsdom

import { defineComponent, nextTick } from 'vue'
import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import type * as ProductApi from '@/modules/products/api'
import type {
  ProductCategoryListItem,
  ProductTagListItem,
  ProductTaxonomyListData,
  ProductTaxonomyOptionItem,
} from '@/modules/products/types'
import type { ApiResponse } from '@/types/api'
import ProductBatchRelationDialog from '@/views/products/components/ProductBatchRelationDialog.vue'

const apiMocks = vi.hoisted(() => ({
  createProductCategory: vi.fn<typeof ProductApi.createProductCategory>(),
  createProductTag: vi.fn<typeof ProductApi.createProductTag>(),
  getProductCategoryList: vi.fn<typeof ProductApi.getProductCategoryList>(),
  getProductTagList: vi.fn<typeof ProductApi.getProductTagList>(),
}))

vi.mock('@/modules/products/api', () => apiMocks)
vi.mock('@/composables/useMessage', () => ({
  useMessage: () => ({
    error: vi.fn<(content: string) => void>(),
    success: vi.fn<(content: string) => void>(),
    warning: vi.fn<(content: string) => void>(),
  }),
}))
vi.mock('@/stores/permission', () => ({
  usePermissionStore: () => ({
    hasPermission: () => true,
  }),
}))

const AppModalStub = defineComponent({
  props: {
    modelValue: Boolean,
  },
  template: `
    <div v-if="modelValue" class="modal-stub">
      <slot name="header" />
      <slot />
      <slot name="footer" />
    </div>
  `,
})

const AppTabsStub = defineComponent({
  props: {
    modelValue: String,
    options: {
      type: Array,
      default: () => [],
    },
  },
  emits: ['update:modelValue'],
  template: `
    <div>
      <button
        v-for="option in options"
        :key="option.value"
        type="button"
        :data-tab="option.value"
        @click="$emit('update:modelValue', option.value)"
      >
        {{ option.label }}
      </button>
    </div>
  `,
})

const AppSearchInputStub = defineComponent({
  props: {
    modelValue: String,
  },
  emits: ['update:modelValue', 'search', 'clear'],
  template: `
    <input
      class="search-stub"
      :value="modelValue"
      @input="$emit('update:modelValue', $event.target.value)"
      @keydown.enter.prevent="$emit('search', $event.target.value)"
    />
  `,
})

const SlotStub = defineComponent({
  template: '<div><slot /></div>',
})

const category: ProductCategoryListItem = {
  id: 11,
  name: '礼盒',
  code: 'GIFT',
  description: '',
  sort_order: 0,
  is_system: false,
  is_active: true,
  product_count: 0,
  created_at: '2026-11-25T10:00:00+08:00',
  updated_at: '2026-11-25T10:00:00+08:00',
}

const systemCategory: ProductCategoryListItem = {
  ...category,
  id: 12,
  name: '未分类',
  code: 'UNCATEGORIZED',
  is_system: true,
}

const tag: ProductTagListItem = {
  id: 21,
  name: '热销',
  description: '',
  is_active: true,
  product_count: 0,
  created_at: '2026-11-25T10:00:00+08:00',
  updated_at: '2026-11-25T10:00:00+08:00',
}

function listResponse<T extends ProductTaxonomyOptionItem>(
  results: T[],
): ApiResponse<ProductTaxonomyListData<T>> {
  return {
    code: 200,
    message: '查询成功。',
    data: {
      count: results.length,
      page: 1,
      page_size: 50,
      total_pages: 1,
      results,
    },
  }
}

async function mountDialog() {
  const wrapper = mount(ProductBatchRelationDialog, {
    props: {
      modelValue: false,
      selectedCount: 3,
      submitting: false,
    },
    global: {
      stubs: {
        AppModal: AppModalStub,
        AppTabs: AppTabsStub,
        AppSearchInput: AppSearchInputStub,
        Transition: SlotStub,
        TransitionGroup: SlotStub,
      },
    },
  })
  await wrapper.setProps({ modelValue: true })
  await flushPromises()
  return wrapper
}

describe('ProductBatchRelationDialog', () => {
  beforeEach(() => {
    apiMocks.createProductCategory.mockReset()
    apiMocks.createProductTag.mockReset()
    apiMocks.getProductCategoryList.mockReset()
    apiMocks.getProductTagList.mockReset()
    apiMocks.getProductCategoryList.mockResolvedValue(listResponse([category, systemCategory]))
    apiMocks.getProductTagList.mockResolvedValue(listResponse([tag]))
  })

  it('跨 Tab 保留待添加分类和标签，并组合提交添加载荷', async () => {
    const wrapper = await mountDialog()

    expect(wrapper.findAll('button.relation-option')).toHaveLength(1)
    await wrapper.get('button.relation-option').trigger('click')
    expect(wrapper.text()).toContain('已选清单（1）')

    await wrapper.get('[data-tab="tag"]').trigger('click')
    await flushPromises()
    await wrapper.get('button.relation-option').trigger('click')

    expect(wrapper.text()).toContain('已选清单（2）')
    expect(wrapper.find('.relation-options.is-tag-cloud .option-check').exists()).toBe(false)

    await wrapper.get('.footer-actions button:last-child').trigger('click')
    expect(wrapper.emitted('submit')).toEqual([[
      {
        categoryIds: [11],
        tagIds: [21],
      },
    ]])
  })

  it('标签再次点击不会取消选择，只能从右侧待添加清单移出', async () => {
    const wrapper = await mountDialog()
    await wrapper.get('[data-tab="tag"]').trigger('click')
    await flushPromises()

    const tagOption = wrapper.get('button.relation-option')
    await tagOption.trigger('click')
    await tagOption.trigger('click')
    expect(wrapper.text()).toContain('已选清单（1）')

    await wrapper.get('button[aria-label="移出待添加标签：热销"]').trigger('click')
    expect(wrapper.text()).toContain('已选清单（0）')
  })

  it('回车创建新分类后直接加入待添加清单', async () => {
    apiMocks.createProductCategory.mockResolvedValue({
      code: 200,
      message: '商品分类创建成功。',
      data: {
        ...category,
        id: 31,
        name: '新品分类',
      },
    })
    const wrapper = await mountDialog()

    const searchInput = wrapper.get('input.search-stub')
    await searchInput.setValue('新品分类')
    await nextTick()
    await searchInput.trigger('keydown.enter')
    await flushPromises()

    expect(apiMocks.createProductCategory).toHaveBeenCalledWith({
      name: '新品分类',
      description: '',
      sort_order: 0,
      is_active: true,
    })
    expect(wrapper.text()).toContain('已选清单（1）')
    expect(wrapper.text()).toContain('新品分类')
  })

  it('全部清空同时移除待添加分类和标签', async () => {
    const wrapper = await mountDialog()
    await wrapper.get('button.relation-option').trigger('click')
    await wrapper.get('[data-tab="tag"]').trigger('click')
    await flushPromises()
    await wrapper.get('button.relation-option').trigger('click')

    const clearButton = wrapper.findAll('button').find((button) => button.text().includes('全部清空'))
    expect(clearButton).toBeTruthy()
    await clearButton?.trigger('click')
    expect(wrapper.text()).toContain('已选清单（0）')
    expect(wrapper.text()).toContain('尚未选择分类或标签')
  })
})
