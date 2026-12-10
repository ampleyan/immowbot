<script setup>
import { onMounted, ref } from 'vue'
import { api } from '../api.js'

const username = ref('')
const password = ref('')
const users = ref([])
const loading = ref(true)
const creating = ref(false)
const listError = ref('')
const formError = ref('')
const createdUsername = ref('')

async function loadUsers() {
  loading.value = true
  listError.value = ''
  try {
    users.value = await api.listUsers()
  } catch {
    listError.value = 'Could not load accounts.'
  } finally {
    loading.value = false
  }
}

async function createUser() {
  creating.value = true
  formError.value = ''
  createdUsername.value = ''
  try {
    const user = await api.createUser(username.value.trim(), password.value)
    createdUsername.value = user.username
    username.value = ''
    password.value = ''
    await loadUsers()
  } catch (error) {
    try {
      formError.value = JSON.parse(error.message).detail
    } catch {}
    formError.value ||= 'Could not create the account. Try again.'
  } finally {
    creating.value = false
  }
}

onMounted(loadUsers)
</script>

<template>
  <div class="settings-view">
    <header class="settings-header">
      <h1>Users</h1>
    </header>

    <section class="settings-card" aria-labelledby="create-user-heading">
      <div class="settings-card-heading">
        <h2 id="create-user-heading">Create a user</h2>
      </div>
      <form @submit.prevent="createUser">
        <div class="settings-grid user-fields">
          <div class="settings-field">
            <label for="new-username">Username</label>
            <input id="new-username" v-model.trim="username" name="username" autocomplete="off" required minlength="3" pattern="\S{3,}" aria-describedby="new-username-hint" :readonly="creating" />
            <span id="new-username-hint">At least 3 characters, no spaces.</span>
          </div>
          <div class="settings-field">
            <label for="new-password">Initial password</label>
            <input id="new-password" v-model="password" name="password" type="password" autocomplete="new-password" required minlength="8" aria-describedby="new-password-hint" :readonly="creating" />
            <span id="new-password-hint">At least 8 characters.</span>
          </div>
        </div>
        <button type="submit" class="btn btn-primary user-submit" :disabled="creating">
          {{ creating ? 'Creating…' : 'Create user' }}
        </button>
        <p v-if="formError" class="settings-status is-error" role="alert">{{ formError }}</p>
        <p v-if="createdUsername" class="settings-status is-success" role="status">
          Account created for {{ createdUsername }}. They can now sign in.
        </p>
      </form>
    </section>

    <section class="settings-card" aria-labelledby="existing-users-heading">
      <div class="settings-card-heading">
        <h2 id="existing-users-heading">Existing accounts</h2>
      </div>
      <p v-if="loading" role="status">Loading accounts…</p>
      <div v-else-if="listError">
        <p role="alert">{{ listError }}</p>
        <button type="button" class="btn btn-secondary" @click="loadUsers">Retry</button>
      </div>
      <ul v-else class="user-list">
        <li v-for="user in users" :key="user.id">
          <span>{{ user.username }}</span>
          <span>{{ user.is_admin ? 'Administrator' : 'User' }}</span>
        </li>
      </ul>
    </section>
  </div>
</template>

<style scoped>
.user-fields input { min-height: 44px; font-size: 1rem; }
.user-submit { min-height: 44px; margin-top: 1rem; }
.user-list { list-style: none; margin: 0; padding: 0; }
.user-list li { display: flex; justify-content: space-between; gap: .75rem; padding: .6rem 0; }
.user-list li + li { border-top: 1px solid currentColor; }
.user-list span:first-child { overflow-wrap: anywhere; }
</style>
