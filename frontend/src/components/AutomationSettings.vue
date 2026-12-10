<script setup>
import { onMounted, ref } from 'vue'
import { api } from '../api.js'

const { rental } = defineProps({ rental: { type: Boolean, default: false } })

const form = ref({ enabled: false, interval_days: 1, run_at: '08:00' })
const lastRun = ref(null)
const telegram = ref({ available: false, chatId: '' })
const message = ref('')
const failed = ref(false)
const busy = ref(false)
const loaded = ref(false)

function errorText(error, fallback) {
  try {
    const { detail } = JSON.parse(error.message)
    return typeof detail === 'string' ? detail : fallback
  } catch {
    return fallback
  }
}

function report(text, isError = false) {
  message.value = text
  failed.value = isError
}

async function load() {
  try {
    const [automation, notifications] = await Promise.all([api.getAutomation(rental), api.getNotifications()])
    form.value = { enabled: automation.enabled, interval_days: automation.interval_days, run_at: automation.run_at }
    lastRun.value = automation.last_run_at
    telegram.value = { available: notifications.telegram_available, chatId: notifications.telegram_chat_id }
    loaded.value = true
  } catch {
    report('Could not load automatic search settings.', true)
  }
}

async function save() {
  busy.value = true
  try {
    await api.saveAutomation(form.value, rental)
    await api.saveNotifications(telegram.value.chatId.trim())
    report(form.value.enabled ? 'Automatic search saved. It runs at the chosen time.' : 'Automatic search is off.')
  } catch (error) {
    report(errorText(error, 'Could not save automatic search.'), true)
  } finally {
    busy.value = false
  }
}

async function sendTest() {
  busy.value = true
  try {
    await api.saveNotifications(telegram.value.chatId.trim())
    await api.testNotifications()
    report('Test message sent. Check Telegram.')
  } catch (error) {
    report(errorText(error, 'Could not send the Telegram test.'), true)
  } finally {
    busy.value = false
  }
}

onMounted(load)
</script>

<template>
  <fieldset class="automation-settings">
    <legend>Automatic search</legend>
    <label class="automation-toggle">
      <input v-model="form.enabled" type="checkbox" :disabled="!loaded" />
      Run this {{ rental ? 'Rent' : 'Buy' }} search automatically
    </label>
    <div class="automation-schedule">
      <label>
        Repeat
        <select v-model.number="form.interval_days" :disabled="!loaded">
          <option :value="1">Daily</option>
          <option :value="2">Every 2 days</option>
        </select>
      </label>
      <label>
        Time (Brussels)
        <input v-model="form.run_at" type="time" required :disabled="!loaded" />
      </label>
    </div>
    <p class="automation-hint">
      New matches appear in Alerts. {{ lastRun ? 'Last automatic run: ' + new Date(lastRun).toLocaleString() + '.' : 'No automatic run yet.' }}
    </p>
    <label class="automation-telegram">
      Telegram chat ID
      <input v-model="telegram.chatId" type="text" inputmode="numeric" placeholder="123456789" :disabled="!telegram.available" />
    </label>
    <p class="automation-hint">
      <template v-if="telegram.available">Message your bot once, then get your chat ID from @userinfobot. Telegram alerts are optional.</template>
      <template v-else>Telegram is not configured on this server. Alerts stay inside Immowbot.</template>
    </p>
    <div class="automation-actions">
      <button type="button" class="btn btn-secondary" :disabled="!loaded || busy" @click="save">Save automatic search</button>
      <button v-if="telegram.available" type="button" class="btn btn-secondary" :disabled="!loaded || busy || !telegram.chatId.trim()" @click="sendTest">Send Telegram test</button>
    </div>
    <p v-if="message" :role="failed ? 'alert' : 'status'" :class="{ 'data-error': failed }">{{ message }}</p>
  </fieldset>
</template>

<style scoped>
.automation-settings { display: grid; gap: .6rem; margin: .75rem 0; }
.automation-schedule { display: flex; gap: .75rem; flex-wrap: wrap; }
.automation-schedule label, .automation-telegram { display: grid; gap: .2rem; }
.automation-toggle { display: flex; gap: .5rem; align-items: center; }
.automation-hint { margin: 0; font-size: .85rem; opacity: .8; }
.automation-actions { display: flex; gap: .5rem; flex-wrap: wrap; }
</style>
