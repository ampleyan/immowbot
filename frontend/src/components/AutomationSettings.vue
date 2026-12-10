<script setup>
import { onMounted, ref } from 'vue'
import { api } from '../api.js'

const { rental } = defineProps({ rental: { type: Boolean, default: false } })

const form = ref({ enabled: false, interval_days: 1, run_at: '08:00' })
const lastRun = ref(null)
const nextRun = ref(null)
const telegramLinked = ref(false)
const loaded = ref(false)
const loadError = ref('')

function when(value) {
  return new Date(value).toLocaleString('en-GB', { weekday: 'short', day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit', hour12: false })
}

async function load() {
  loadError.value = ''
  try {
    const [automation, notifications] = await Promise.all([api.getAutomation(rental), api.getNotifications()])
    form.value = { enabled: automation.enabled, interval_days: automation.interval_days, run_at: automation.run_at }
    lastRun.value = automation.last_run_at
    nextRun.value = automation.next_run_at
    telegramLinked.value = Boolean(notifications.telegram_chat_id)
    loaded.value = true
  } catch {
    loadError.value = 'Could not load the schedule.'
  }
}

async function save() {
  if (!loaded.value) throw new Error('The schedule did not load, so it was not saved.')
  try {
    const saved = await api.saveAutomation(form.value, rental)
    nextRun.value = null
    return saved
  } catch (error) {
    try {
      throw new Error(JSON.parse(error.message).detail)
    } catch (parsed) {
      throw parsed instanceof SyntaxError || !parsed.message ? new Error('Could not save the schedule.') : parsed
    }
  }
}

defineExpose({ save })
onMounted(load)
</script>

<template>
  <div class="automation-settings">
    <label class="automation-toggle">
      <input v-model="form.enabled" type="checkbox" :disabled="!loaded" />
      Search automatically
    </label>
    <div class="automation-schedule">
      <label>Repeat
        <select v-model.number="form.interval_days" :disabled="!loaded || !form.enabled">
          <option :value="1">Every day</option>
          <option :value="2">Every 2 days</option>
        </select>
      </label>
      <label>At (Brussels time)
        <input v-model="form.run_at" type="time" required :disabled="!loaded || !form.enabled" />
      </label>
    </div>
    <p class="automation-hint" v-if="loadError" role="alert">{{ loadError }} <button type="button" class="btn btn-secondary" @click="load">Retry</button></p>
    <p class="automation-hint" v-else-if="form.enabled && nextRun">Next run {{ when(nextRun) }}<template v-if="lastRun">. Last run {{ when(lastRun) }}</template>.</p>
    <p class="automation-hint" v-else-if="lastRun">Last automatic run {{ when(lastRun) }}.</p>
    <p class="automation-hint">New matches appear in Alerts{{ telegramLinked ? ' and in your Telegram chat' : '' }}.
      <RouterLink v-if="!telegramLinked" to="/manage?section=notifications">Add Telegram</RouterLink>
    </p>
  </div>
</template>
