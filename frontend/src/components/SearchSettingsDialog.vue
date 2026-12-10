<script setup>
import { ref } from 'vue'
import AutomationSettings from './AutomationSettings.vue'
import ScrapeProgress from './ScrapeProgress.vue'

defineProps({
  title: { type: String, required: true },
  subtitle: { type: String, default: '' },
  rental: { type: Boolean, default: false },
  busy: { type: Boolean, default: false },
  canSave: { type: Boolean, default: true },
  canRun: { type: Boolean, default: true },
  message: { type: String, default: '' },
  failed: { type: Boolean, default: false },
  progress: { type: Object, default: null },
})
const emit = defineEmits(['save', 'run', 'cancel'])

const TABS = [['filters', 'Filters'], ['sources', 'Sources'], ['schedule', 'Schedule and alerts']]
const dialog = ref(null)
const schedule = ref(null)
const tab = ref('filters')

function open() {
  tab.value = 'filters'
  if (dialog.value && !dialog.value.open) dialog.value.showModal()
}
function close() { dialog.value?.close() }
function saveSchedule() { return schedule.value?.save() }
function focusTab(event, index) {
  const next = { ArrowRight: index + 1, ArrowLeft: index - 1 }[event.key]
  if (next === undefined) return
  const target = TABS[(next + TABS.length) % TABS.length][0]
  tab.value = target
  event.preventDefault()
  event.currentTarget.parentElement.querySelector(`#settings-tab-${target}`)?.focus()
}

defineExpose({ open, close, saveSchedule })
</script>

<template>
  <dialog ref="dialog" class="settings-dialog" :aria-label="title">
    <header class="settings-dialog-header">
      <div>
        <h2>{{ title }}</h2>
        <p v-if="subtitle">{{ subtitle }}</p>
      </div>
      <button type="button" class="btn btn-secondary" @click="close">Close</button>
    </header>
    <div class="settings-tabs" role="tablist" aria-label="Settings sections">
      <button
        v-for="([key, label], index) in TABS" :id="`settings-tab-${key}`" :key="key" type="button" role="tab"
        :aria-selected="tab === key" :aria-controls="`settings-panel-${key}`" :tabindex="tab === key ? 0 : -1"
        :class="{ active: tab === key }" @click="tab = key" @keydown="focusTab($event, index)"
      >{{ label }}</button>
    </div>
    <div class="settings-panels">
      <section v-show="tab === 'filters'" id="settings-panel-filters" role="tabpanel" aria-labelledby="settings-tab-filters"><slot name="filters" /></section>
      <section v-show="tab === 'sources'" id="settings-panel-sources" role="tabpanel" aria-labelledby="settings-tab-sources"><slot name="sources" /></section>
      <section v-show="tab === 'schedule'" id="settings-panel-schedule" role="tabpanel" aria-labelledby="settings-tab-schedule">
        <AutomationSettings ref="schedule" :rental="rental" />
      </section>
    </div>
    <footer class="settings-dialog-footer">
      <p v-if="message" :class="{ 'data-error': failed }" :role="failed ? 'alert' : 'status'">{{ message }}</p>
      <ScrapeProgress v-if="progress" :state="progress" compact @cancel="emit('cancel')" />
      <div class="settings-dialog-actions">
        <button type="button" class="btn btn-secondary" :disabled="busy || !canSave" @click="emit('save')">Save</button>
        <button type="button" class="btn btn-primary" :disabled="busy || !canSave || !canRun" @click="emit('run')">Save and run search</button>
      </div>
    </footer>
  </dialog>
</template>
