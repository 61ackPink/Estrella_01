<script setup lang="ts">
// 这个组件负责：统一开始时间和结束时间的日历、时间选择、清空与响应式布局

import { computed, nextTick, onBeforeUnmount, onMounted, ref } from 'vue'
import type { CSSProperties } from 'vue'

type PickerType = 'start' | 'end'

const props = defineProps<{
  start: string
  end: string
  startLabel?: string
  endLabel?: string
  compact?: boolean
}>()

const emit = defineEmits<{
  'update:start': [value: string]
  'update:end': [value: string]
  change: []
  clear: []
}>()

const pickerTypes: PickerType[] = ['start', 'end']
const weekdays = ['一', '二', '三', '四', '五', '六', '日']
const rootRef = ref<HTMLElement | null>(null)
const calendarPanelRef = ref<HTMLElement | null>(null)
const triggerButtons = ref<Partial<Record<PickerType, HTMLButtonElement>>>({})
const activePicker = ref<PickerType | null>(null)
const opensUpward = ref(false)
const calendarStyle = ref<CSSProperties>({})
const draftDate = ref(new Date())
const viewYear = ref(new Date().getFullYear())
const viewMonth = ref(new Date().getMonth())

function parseValue(value: string) {
  const match = value.match(/^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})$/)
  if (!match) return null
  return new Date(Number(match[1]), Number(match[2]) - 1, Number(match[3]), Number(match[4]), Number(match[5]))
}

function serializeValue(date: Date) {
  const pad = (value: number) => String(value).padStart(2, '0')
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(date.getHours())}:${pad(date.getMinutes())}`
}

function getValue(type: PickerType) {
  return type === 'start' ? props.start : props.end
}

function getLabel(type: PickerType) {
  return type === 'start' ? props.startLabel || '开始时间' : props.endLabel || '结束时间'
}

function formatValue(value: string, type: PickerType) {
  const date = parseValue(value)
  if (!date) return getLabel(type)
  const pad = (item: number) => String(item).padStart(2, '0')
  return `${date.getFullYear()}/${pad(date.getMonth() + 1)}/${pad(date.getDate())} ${pad(date.getHours())}:${pad(date.getMinutes())}`
}

function formatTimePart(value: number) {
  return String(value).padStart(2, '0')
}

const calendarDays = computed(() => {
  const firstDay = new Date(viewYear.value, viewMonth.value, 1)
  const firstCell = new Date(viewYear.value, viewMonth.value, 1 - ((firstDay.getDay() + 6) % 7))
  return Array.from({ length: 42 }, (_, index) => {
    const date = new Date(firstCell)
    date.setDate(firstCell.getDate() + index)
    return {
      date,
      key: `${date.getFullYear()}-${date.getMonth()}-${date.getDate()}`,
      currentMonth: date.getMonth() === viewMonth.value,
    }
  })
})

const draftInvalid = computed(() => {
  const limit = parseValue(activePicker.value === 'start' ? props.end : props.start)
  if (!limit) return false
  return activePicker.value === 'start' ? draftDate.value > limit : draftDate.value < limit
})

function openPicker(type: PickerType) {
  if (activePicker.value === type) {
    activePicker.value = null
    calendarStyle.value = {}
    return
  }

  const current = parseValue(getValue(type)) || new Date()
  draftDate.value = new Date(current)
  viewYear.value = current.getFullYear()
  viewMonth.value = current.getMonth()
  activePicker.value = type
  void nextTick(updateCalendarPosition)
}

function setTriggerButton(type: PickerType, element: unknown) {
  if (element instanceof HTMLButtonElement) {
    triggerButtons.value[type] = element
  }
}

function updateCalendarPosition() {
  const type = activePicker.value
  const triggerButton = type ? triggerButtons.value[type] : undefined
  if (!type || !triggerButton) return

  const trigger = triggerButton.getBoundingClientRect()
  const renderedPanel = calendarPanelRef.value?.getBoundingClientRect()
  const panelWidth = Math.min(320, window.innerWidth - 16)
  const panelHeight = Math.min(renderedPanel?.height || 420, window.innerHeight - 16)
  const spaceBelow = window.innerHeight - trigger.bottom - 12
  const spaceAbove = trigger.top - 12

  opensUpward.value = spaceBelow < panelHeight && spaceAbove > spaceBelow

  const preferredLeft = type === 'end'
    ? trigger.right - panelWidth
    : trigger.left
  const left = Math.min(
    Math.max(preferredLeft, 8),
    window.innerWidth - panelWidth - 8,
  )
  const top = opensUpward.value
    ? Math.max(8, trigger.top - panelHeight - 7)
    : Math.min(trigger.bottom + 7, window.innerHeight - panelHeight - 8)

  calendarStyle.value = {
    top: `${top}px`,
    left: `${left}px`,
    width: `${panelWidth}px`,
    maxHeight: 'calc(100dvh - 16px)',
    overflowY: 'auto',
  }
}

function changeMonth(offset: number) {
  const next = new Date(viewYear.value, viewMonth.value + offset, 1)
  viewYear.value = next.getFullYear()
  viewMonth.value = next.getMonth()
}

function isSameDay(first: Date, second: Date) {
  return first.getFullYear() === second.getFullYear() && first.getMonth() === second.getMonth() && first.getDate() === second.getDate()
}

function isDayDisabled(date: Date) {
  const limit = parseValue(activePicker.value === 'start' ? props.end : props.start)
  if (!limit) return false
  const dayStart = new Date(date.getFullYear(), date.getMonth(), date.getDate())
  const dayEnd = new Date(date.getFullYear(), date.getMonth(), date.getDate(), 23, 59, 59)
  return activePicker.value === 'start' ? dayStart > limit : dayEnd < limit
}

function selectDay(date: Date) {
  if (isDayDisabled(date)) return
  const next = new Date(draftDate.value)
  next.setFullYear(date.getFullYear(), date.getMonth(), date.getDate())
  draftDate.value = next
}

function updateTime(type: 'hour' | 'minute', event: Event) {
  const rawValue = Number((event.target as HTMLInputElement).value)
  const value = type === 'hour' ? Math.min(23, Math.max(0, rawValue)) : Math.min(59, Math.max(0, rawValue))
  const next = new Date(draftDate.value)

  if (type === 'hour') {
    next.setHours(value)
  } else {
    next.setMinutes(value)
  }

  draftDate.value = next
}

function selectNow() {
  draftDate.value = new Date()
  viewYear.value = draftDate.value.getFullYear()
  viewMonth.value = draftDate.value.getMonth()
}

function confirmSelection() {
  if (!activePicker.value || draftInvalid.value) return
  const type = activePicker.value
  const value = serializeValue(draftDate.value)

  if (type === 'start') {
    emit('update:start', value)
  } else {
    emit('update:end', value)
  }

  activePicker.value = null
  calendarStyle.value = {}
  emit('change')
}

function clearRange() {
  emit('update:start', '')
  emit('update:end', '')
  activePicker.value = null
  calendarStyle.value = {}
  emit('clear')
  emit('change')
}

function handleOutsideClick(event: MouseEvent) {
  const target = event.target as Node
  if (
    !rootRef.value?.contains(target)
    && !calendarPanelRef.value?.contains(target)
  ) {
    activePicker.value = null
    calendarStyle.value = {}
  }
}

function handleKeydown(event: KeyboardEvent) {
  if (event.key === 'Escape') {
    activePicker.value = null
    calendarStyle.value = {}
  }
}

function handleViewportChange() {
  if (activePicker.value) updateCalendarPosition()
}

onMounted(() => {
  document.addEventListener('mousedown', handleOutsideClick)
  document.addEventListener('keydown', handleKeydown)
  document.addEventListener('scroll', handleViewportChange, true)
  window.addEventListener('resize', handleViewportChange)
})

onBeforeUnmount(() => {
  document.removeEventListener('mousedown', handleOutsideClick)
  document.removeEventListener('keydown', handleKeydown)
  document.removeEventListener('scroll', handleViewportChange, true)
  window.removeEventListener('resize', handleViewportChange)
})
</script>

<template>
  <div ref="rootRef" class="app-date-time-range" :class="{ 'is-compact': compact }">
    <template v-for="(type, index) in pickerTypes" :key="type">
      <i v-if="index" class="range-arrow bi bi-arrow-right" aria-hidden="true"></i>
      <div class="picker-field" :class="{ 'is-open': activePicker === type }">
        <span v-if="!compact" class="field-label">{{ getLabel(type) }}</span>
        <button :ref="(element) => setTriggerButton(type, element)" class="date-time-control" type="button"
          aria-haspopup="dialog" :aria-expanded="activePicker === type" @click="openPicker(type)">
          <i class="bi bi-calendar3" aria-hidden="true"></i>
          <span :class="{ 'is-placeholder': !getValue(type) }">{{ formatValue(getValue(type), type) }}</span>
          <i class="bi bi-chevron-down control-arrow" aria-hidden="true"></i>
        </button>

      </div>
    </template>

    <button v-if="start || end" class="clear-button" type="button" @click="clearRange"><i
        class="bi bi-x-lg"></i>清空时间</button>

    <Teleport to="body">
      <Transition name="calendar-pop">
        <div v-if="activePicker" ref="calendarPanelRef" class="calendar-panel" :class="{ 'opens-upward': opensUpward }"
          :style="calendarStyle" role="dialog" :aria-label="`${getLabel(activePicker)}选择器`">
          <div class="calendar-header">
            <button type="button" aria-label="上个月" @click="changeMonth(-1)"><i class="bi bi-chevron-left"></i></button>
            <strong>{{ viewYear }}年 {{ viewMonth + 1 }}月</strong>
            <button type="button" aria-label="下个月" @click="changeMonth(1)"><i class="bi bi-chevron-right"></i></button>
          </div>
          <div class="calendar-weekdays"><span v-for="day in weekdays" :key="day">{{ day }}</span></div>
          <div class="calendar-grid">
            <button v-for="item in calendarDays" :key="item.key" type="button" :disabled="isDayDisabled(item.date)"
              :class="{ 'is-outside': !item.currentMonth, 'is-selected': isSameDay(item.date, draftDate) }"
              @click="selectDay(item.date)">{{ item.date.getDate() }}</button>
          </div>
          <div class="time-row">
            <span>时间</span>
            <input type="number" min="0" max="23" :value="formatTimePart(draftDate.getHours())" aria-label="小时"
              @input="updateTime('hour', $event)" />
            <b>:</b>
            <input type="number" min="0" max="59" :value="formatTimePart(draftDate.getMinutes())" aria-label="分钟"
              @input="updateTime('minute', $event)" />
          </div>
          <div class="calendar-footer">
            <button class="text-button" type="button" @click="selectNow">此刻</button>
            <span v-if="draftInvalid" class="range-error">{{ activePicker === 'start' ? '不能晚于结束时间' : '不能早于开始时间'
              }}</span>
            <button class="confirm-button" type="button" :disabled="draftInvalid" @click="confirmSelection">确定</button>
          </div>
        </div>
      </Transition>
    </Teleport>
  </div>
</template>

<style scoped>
.app-date-time-range {
  display: flex;
  min-height: 72px;
  align-items: end;
  gap: var(--space-3);
  padding: var(--space-3);
  border: 1px solid var(--color-divider);
  border-radius: var(--radius-card);
  background: var(--color-surface);
}

.app-date-time-range.is-compact {
  min-height: 0;
  align-items: center;
  gap: var(--space-2);
  padding: 0;
  border: 0;
  background: transparent;
}

.is-compact .date-time-control {
  width: 164px;
}

.is-compact .range-arrow {
  display: none;
}

.is-compact .clear-button {
  width: var(--control-height-default);
  padding: 0;
  justify-content: center;
}

.is-compact .clear-button i {
  margin: 0;
}

.is-compact .clear-button {
  font-size: 0;
}

.is-compact .clear-button i {
  font-size: var(--font-size-body);
}

.picker-field {
  position: relative;
  display: grid;
  gap: var(--space-2);
}

.field-label {
  color: var(--color-text-muted);
  font-size: var(--font-size-secondary);
}

.date-time-control {
  display: flex;
  width: 230px;
  height: var(--control-height-default);
  align-items: center;
  gap: var(--space-2);
  padding: 0 var(--space-3);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-control);
  color: var(--color-text);
  background: var(--color-input-background);
  cursor: pointer;
  font: inherit;
  text-align: left;
  transition: var(--transition-hover);
}

.date-time-control:hover {
  border-color: var(--color-hover-border);
  background: var(--color-surface);
}

.date-time-control:focus-visible {
  border-color: var(--color-hover-border);
}

.is-open .date-time-control {
  border-color: var(--color-primary);
  background: var(--color-surface);
  box-shadow: var(--shadow-focus);
}

.date-time-control>span {
  flex: 1;
}

.date-time-control .is-placeholder,
.control-arrow {
  color: var(--color-text-muted);
}

.range-arrow {
  height: var(--control-height-default);
  color: var(--color-text-muted);
  line-height: var(--control-height-default);
}

.calendar-panel {
  position: fixed;
  z-index: 1100;
  width: 320px;
  padding: var(--space-3);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-panel);
  background: var(--color-surface);
  box-shadow: var(--shadow-dropdown);
}

.calendar-panel.opens-upward {
  transform-origin: bottom;
}

.calendar-header,
.calendar-footer,
.time-row {
  display: flex;
  align-items: center;
}

.calendar-header {
  justify-content: space-between;
  margin-bottom: var(--space-3);
}

.calendar-header strong {
  color: var(--color-heading);
  font-size: var(--font-size-body);
}

.calendar-header button {
  display: grid;
  width: 32px;
  height: 32px;
  padding: 0;
  border: 0;
  border-radius: var(--radius-small);
  color: var(--color-text-secondary);
  background: transparent;
  cursor: pointer;
  place-items: center;
}

.calendar-header button:hover {
  color: var(--color-primary);
  background: var(--color-hover-background);
}

.calendar-weekdays,
.calendar-grid {
  display: grid;
  grid-template-columns: repeat(7, 1fr);
}

.calendar-weekdays {
  margin-bottom: var(--space-1);
  color: var(--color-text-muted);
  font-size: var(--font-size-caption);
  text-align: center;
}

.calendar-grid {
  gap: 3px;
}

.calendar-grid button {
  height: 34px;
  padding: 0;
  border: 1px solid transparent;
  border-radius: var(--radius-small);
  color: var(--color-text);
  background: transparent;
  cursor: pointer;
  font: inherit;
  font-size: var(--font-size-secondary);
  transition: var(--transition-hover);
}

.calendar-grid button:hover:not(:disabled):not(.is-selected) {
  border-color: var(--color-hover-border);
  background: var(--color-hover-background);
}

.calendar-grid .is-outside {
  color: var(--color-text-muted);
  opacity: .58;
}

.calendar-grid .is-selected {
  border-color: var(--color-primary);
  color: var(--color-primary);
  background: var(--color-primary-soft);
  font-weight: 700;
}

.calendar-grid button:disabled {
  cursor: not-allowed;
  opacity: .25;
}

.time-row {
  gap: var(--space-2);
  margin-top: var(--space-3);
  padding-top: var(--space-3);
  border-top: 1px solid var(--color-divider);
  color: var(--color-text-secondary);
  font-size: var(--font-size-secondary);
}

.time-row input {
  width: 58px;
  height: 34px;
  padding: 0 var(--space-2);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-small);
  appearance: textfield;
  color: var(--color-text);
  background: var(--color-input-background);
  font: inherit;
  text-align: center;
  outline: 0;
}

.time-row input::-webkit-inner-spin-button,
.time-row input::-webkit-outer-spin-button {
  margin: 0;
  appearance: none;
}

.time-row input:focus {
  border-color: var(--color-primary);
  box-shadow: var(--shadow-focus);
}

.calendar-footer {
  gap: var(--space-2);
  margin-top: var(--space-3);
}

.calendar-footer button {
  min-height: 34px;
  padding: 0 var(--space-3);
  border-radius: var(--radius-control);
  cursor: pointer;
  font: inherit;
  font-size: var(--font-size-secondary);
}

.text-button {
  border: 0;
  color: var(--color-primary);
  background: transparent;
}

.text-button:hover {
  background: var(--color-hover-background);
}

.confirm-button {
  margin-left: auto;
  border: 1px solid var(--color-primary);
  color: var(--color-on-accent);
  background: var(--color-primary);
}

.confirm-button:hover:not(:disabled) {
  border-color: var(--color-primary-hover);
  background: var(--color-primary-hover);
}

.confirm-button:disabled {
  cursor: not-allowed;
  opacity: .45;
}

.range-error {
  color: var(--color-danger);
  font-size: var(--font-size-caption);
}

.clear-button {
  display: inline-flex;
  min-height: var(--control-height-default);
  align-items: center;
  gap: var(--space-2);
  margin-left: auto;
  padding: 0 var(--space-3);
  border: 1px solid transparent;
  border-radius: var(--radius-control);
  color: var(--color-primary);
  background: transparent;
  cursor: pointer;
  font: inherit;
  font-size: var(--font-size-secondary);
  transition: var(--transition-hover);
}

.clear-button:hover {
  border-color: var(--color-hover-border);
  background: var(--color-hover-background);
}

.clear-button:focus-visible {
  border-color: var(--color-hover-border);
}

.calendar-pop-enter-active,
.calendar-pop-leave-active {
  transition: opacity 140ms ease, transform 140ms ease;
}

.calendar-pop-enter-from,
.calendar-pop-leave-to {
  opacity: 0;
  transform: translateY(-4px);
}

@media (max-width: 760px) {
  .app-date-time-range {
    display: grid;
    grid-template-columns: 1fr;
    align-items: stretch;
  }

  .app-date-time-range.is-compact {
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: var(--space-2);
  }

  .is-compact .date-time-control {
    width: 100%;
    min-width: 0;
    height: var(--control-height-large);
  }

  .is-compact .clear-button {
    grid-column: 1/-1;
    justify-self: end;
  }

  .date-time-control {
    width: 100%;
    height: var(--control-height-large);
  }

  .range-arrow {
    display: none;
  }

  .calendar-grid {
    gap: 1px;
  }

  .calendar-grid button {
    height: 30px;
  }

  .calendar-header {
    margin-bottom: var(--space-2);
  }

  .time-row {
    margin-top: var(--space-2);
    padding-top: var(--space-2);
  }

  .calendar-footer {
    margin-top: var(--space-2);
  }

  .clear-button {
    width: max-content;
    min-height: var(--control-height-large);
    margin-left: 0;
  }
}

@media (prefers-reduced-motion: reduce) {

  .calendar-pop-enter-active,
  .calendar-pop-leave-active {
    transition: none;
  }
}
</style>
