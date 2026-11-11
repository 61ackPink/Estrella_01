// 表单弹窗共用的关闭守卫，负责未保存提醒和错误字段定位

import { computed, nextTick, ref, type Ref } from 'vue'

interface FormModalGuardOptions {
  isOpen: Ref<boolean>
  isSubmitting: Ref<boolean>
  getSnapshot: () => unknown
}

function serializeSnapshot(value: unknown) {
  return JSON.stringify(value)
}

export function useFormModalGuard(options: FormModalGuardOptions) {
  const initialSnapshot = ref('')
  const isDiscardOpen = ref(false)

  const isDirty = computed(() => (
    options.isOpen.value && serializeSnapshot(options.getSnapshot()) !== initialSnapshot.value
  ))

  function captureInitialState() {
    initialSnapshot.value = serializeSnapshot(options.getSnapshot())
  }

  function requestClose() {
    if (options.isSubmitting.value) return

    if (isDirty.value) {
      isDiscardOpen.value = true
      return
    }

    options.isOpen.value = false
  }

  function handleModelUpdate(value: boolean) {
    if (value) {
      options.isOpen.value = true
      return
    }

    requestClose()
  }

  function discardChanges() {
    isDiscardOpen.value = false
    options.isOpen.value = false
  }

  function closeAfterSave() {
    captureInitialState()
    options.isOpen.value = false
  }

  async function focusFirstInvalidField(form: HTMLFormElement | null) {
    await nextTick()
    const invalidField = form?.querySelector<HTMLElement>('[aria-invalid="true"]')
    if (!invalidField) return

    const field = invalidField.matches('input, textarea, select, button, [tabindex]')
      ? invalidField
      : invalidField.querySelector<HTMLElement>('input, textarea, select, button, [tabindex]')
    if (!field) return

    invalidField.scrollIntoView({ block: 'center', behavior: 'smooth' })
    field.focus({ preventScroll: true })
  }

  return {
    isDirty,
    isDiscardOpen,
    captureInitialState,
    requestClose,
    handleModelUpdate,
    discardChanges,
    closeAfterSave,
    focusFirstInvalidField,
  }
}
