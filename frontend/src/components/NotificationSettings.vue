<script setup>
import { onMounted, ref } from 'vue'
import { api } from '../api.js'

const available = ref(false)
const chatId = ref('')
const loaded = ref(false)
const busy = ref(false)
const message = ref('')
const failed = ref(false)

function report(text, isError = false) {
  message.value = text
  failed.value = isError
}

function detail(error, fallback) {
  try {
    return JSON.parse(error.message).detail || fallback
  } catch {
    return fallback
  }
}

async function load() {
  try {
    const notifications = await api.getNotifications()
    available.value = notifications.telegram_available
    chatId.value = notifications.telegram_chat_id
    loaded.value = true
  } catch {
    report('Could not load notification settings.', true)
  }
}

async function run(action, success, fallback) {
  busy.value = true
  try {
    await action()
    report(success)
  } catch (error) {
    report(detail(error, fallback), true)
  } finally {
    busy.value = false
  }
}

const save = () => run(() => api.saveNotifications(chatId.value.trim()), chatId.value.trim() ? 'Telegram chat saved.' : 'Telegram alerts are off.', 'Could not save the chat ID.')
const sendTest = () => run(async () => { await api.saveNotifications(chatId.value.trim()); await api.testNotifications() }, 'Test message sent. Check Telegram.', 'Could not send the test message.')

onMounted(load)
</script>

<template>
  <section class="notification-settings" aria-labelledby="notification-title">
    <h2 id="notification-title">Notifications</h2>
    <p>New matches always appear in Alerts. Add Telegram to also get a message after each automatic search.</p>
    <template v-if="available">
      <ol class="notification-steps">
        <li>Open your Immowbot bot in Telegram and press Start.</li>
        <li>Message @userinfobot to get your chat ID.</li>
        <li>Paste the ID below, save, then send a test message.</li>
      </ol>
      <label class="filter-field">Telegram chat ID
        <input v-model="chatId" type="text" inputmode="numeric" placeholder="123456789" :disabled="!loaded" />
      </label>
      <div class="notification-actions">
        <button type="button" class="btn btn-primary" :disabled="!loaded || busy" @click="save">Save</button>
        <button type="button" class="btn btn-secondary" :disabled="!loaded || busy || !chatId.trim()" @click="sendTest">Send test message</button>
      </div>
    </template>
    <p v-else-if="loaded">Telegram is not set up on this server. Ask the administrator to add a bot token.</p>
    <p v-if="message" :class="{ 'data-error': failed }" :role="failed ? 'alert' : 'status'">{{ message }}</p>
  </section>
</template>

<style scoped>
.notification-settings { display: grid; gap: .75rem; max-width: 34rem; padding: 1rem 0; }
.notification-steps { margin: 0; padding-inline-start: 1.3rem; display: grid; gap: .25rem; }
.notification-actions { display: flex; gap: .5rem; flex-wrap: wrap; }
</style>
