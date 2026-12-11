<script setup>
import { computed, defineAsyncComponent, nextTick, onMounted, onUnmounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { api } from './api.js'
import Login from './components/Login.vue'
import Register from './components/Register.vue'
import HomeView from './views/HomeView.vue'
import BuySearchSettings from './components/BuySearchSettings.vue'
const Listings = defineAsyncComponent(() => import('./views/Listings.vue'))
const RentSearch = defineAsyncComponent(() => import('./views/RentSearch.vue'))
const Alerts = defineAsyncComponent(() => import('./views/Alerts.vue'))
const Lists = defineAsyncComponent(() => import('./views/Lists.vue'))
const Pipeline = defineAsyncComponent(() => import('./views/Pipeline.vue'))
const HelpModal = defineAsyncComponent(() => import('./components/HelpModal.vue'))
const Manage = defineAsyncComponent(() => import('./views/Manage.vue'))
import { applyTheme, theme, toggleTheme } from './composables/theme.js'

applyTheme()

const route = useRoute()
const router = useRouter()

const tab = computed(() => {
  const p = route.path.replace(/^\//, '') || 'home'
  if (p === 'active') return 'listings'
  if (p === 'tools' || p === 'settings') return 'manage'
  return p
})
const isRent = computed(() => tab.value === 'rent' || tab.value === 'rent-pipeline')
const isNew = computed(() => tab.value === 'listings' && route.query.triage === 'new')

const showHelp = ref(false)
const authenticated = ref(false)
const isAdmin = ref(false)
const username = ref('')
const checkingAuth = ref(true)
const newPropertyCount = ref(0)
const unreadAlertCount = ref(0)
const accountMenu = ref(null)
const appVersion = ref('')
const loggingOut = ref(false)
const logoutError = ref('')

async function loadNewPropertyCount() {
  try {
    const summary = await api.getBriefSummary()
    newPropertyCount.value = summary.new_count || 0
    unreadAlertCount.value = summary.unread_alert_count || 0
  } catch {}
}

const inviteToken = computed(() => route.name === 'register' ? route.params.token : null)
const buySettings = ref(null)
const idleCollection = { alive: false, queued: false }
const collectionState = ref(idleCollection)
const rentCollectionState = ref(idleCollection)
const activeSearches = computed(() => [collectionState.value, rentCollectionState.value]
  .filter(state => state.alive || state.queued))
const runningSearch = computed(() => activeSearches.value.find(state => state.alive) || idleCollection)
let saleStream = null
let rentProgressTimer = null
let rentProgressGeneration = 0

function publishRentProgress(progress) {
  if (typeof progress?.alive !== 'boolean') return
  const current = rentCollectionState.value
  if (current.started_at && (progress.started_at && progress.started_at < current.started_at)) return
  rentCollectionState.value = progress
}

function closeProgressStreams() {
  saleStream?.close()
  clearTimeout(rentProgressTimer)
  rentProgressGeneration++
}

function connectProgressStreams() {
  closeProgressStreams()
  collectionState.value = idleCollection
  rentCollectionState.value = idleCollection
  saleStream = new EventSource('/api/runs/stream?transaction=sale')
  saleStream.onmessage = event => {
    collectionState.value = JSON.parse(event.data)
  }

  const generation = rentProgressGeneration
  async function pollRentProgress() {
    const previous = rentCollectionState.value
    try {
      const progress = await api.getRentProgress()
      if (generation === rentProgressGeneration && rentCollectionState.value === previous) publishRentProgress(progress)
    } catch {
      if (generation === rentProgressGeneration && rentCollectionState.value === previous && (previous.alive || previous.queued)) {
        rentCollectionState.value = { ...previous, reconnecting: true }
      }
    }
    if (generation === rentProgressGeneration) {
      rentProgressTimer = setTimeout(pollRentProgress, 2500)
    }
  }
  pollRentProgress()
}

let alertInterval = null

async function markAuthenticated() {
  const user = await api.me()
  username.value = user.username || ''
  isAdmin.value = Boolean(user.is_admin)
  authenticated.value = true
  connectProgressStreams()
  loadNewPropertyCount()
  if (alertInterval) clearInterval(alertInterval)
  alertInterval = setInterval(loadNewPropertyCount, 60000)
  api.health().then(h => { appVersion.value = h.version || '' }).catch(() => {})
}

async function logout() {
  loggingOut.value = true
  logoutError.value = ''
  try {
    await api.logout()
    window.location.replace('/home')
  } catch {
    logoutError.value = 'Could not log out. Try again.'
    loggingOut.value = false
  }
}

watch(collectionState, (state, prev) => {
  if (prev.alive && !state.alive) loadNewPropertyCount()
})

watch([() => route.path, isAdmin, authenticated], ([path, admin, loggedIn]) => {
  if (path === '/settings' && loggedIn && !admin) router.replace('/home')
})

function openBuySettingsFromRoute() {
  if (tab.value === 'listings' && route.query.settings === 'open' && buySettings.value) {
    buySettings.value.open()
    router.replace({ path: '/active' })
  }
}
watch(() => route.fullPath, openBuySettingsFromRoute, { flush: 'post' })

function closeAccountMenu(event) {
  const menu = accountMenu.value
  if (menu?.open && (!event || event.type === 'keydown' || !menu.contains(event.target))) menu.open = false
}

onMounted(async () => {
  document.addEventListener('click', closeAccountMenu)
  document.addEventListener('keydown', event => { if (event.key === 'Escape') closeAccountMenu(event) })
  try {
    await markAuthenticated()
  } catch {
    authenticated.value = false
  } finally {
    checkingAuth.value = false
    await nextTick()
    openBuySettingsFromRoute()
  }
})

onUnmounted(() => {
  document.removeEventListener('click', closeAccountMenu)
  closeProgressStreams()
  if (alertInterval) clearInterval(alertInterval)
})
</script>

<template>
  <Register v-if="inviteToken" :token="inviteToken" @authenticated="markAuthenticated(); checkingAuth = false" />
  <Login v-else-if="!checkingAuth && !authenticated" @authenticated="markAuthenticated" />
  <div v-else-if="authenticated" class="app">
    <BuySearchSettings ref="buySettings" :collection-state="collectionState" />
    <div class="main">
      <a class="skip-link" href="#main-content">Skip to content</a>
      <header class="workspace-header">
        <div class="workspace-header-row">
          <RouterLink class="mobile-brand" to="/home" aria-label="Makelaartje home">Makelaartje</RouterLink>
          <nav class="primary-nav" aria-label="App tools">
            <RouterLink class="workspace-utility-link desktop-nav" to="/home" :aria-current="tab === 'home' ? 'page' : undefined">Home</RouterLink>
            <RouterLink class="workspace-utility-link alerts-link desktop-nav" to="/alerts" :aria-current="tab === 'alerts' ? 'page' : undefined">
              Alerts<span v-if="unreadAlertCount" class="count-badge" :aria-label="`${unreadAlertCount} unread`">{{ unreadAlertCount }}</span>
            </RouterLink>
            <RouterLink class="workspace-utility-link" to="/manage" :aria-current="tab === 'manage' ? 'page' : undefined">Manage</RouterLink>
          </nav>
          <nav class="workspace-switcher desktop-nav" aria-label="Home and workspaces">
            <RouterLink class="workspace-link" :class="{ 'is-selected': !isRent && ['listings', 'lists', 'pipeline'].includes(tab) }" to="/active">Buy</RouterLink>
            <RouterLink class="workspace-link" :class="{ 'is-selected': isRent }" to="/rent">Rent</RouterLink>
          </nav>
          <nav class="workspace-utilities" aria-label="Account">
            <details ref="accountMenu" class="account-menu">
              <summary class="workspace-utility-link" aria-label="Account menu" :title="`Signed in as ${username}`"><span class="account-initial" aria-hidden="true">{{ (username || '?').charAt(0) }}</span>{{ username || 'Account' }}</summary>
              <div class="account-menu-panel">
                <p class="account-menu-user"><small>Signed in as</small>{{ username }}</p>
                <button type="button" @click="showHelp = true; closeAccountMenu()">Help</button>
                <button type="button" @click="toggleTheme">{{ theme === 'vlaams' ? 'Use default theme' : 'Use Vlaams theme' }}</button>
                <button type="button" :disabled="loggingOut" @click="logout">{{ loggingOut ? 'Logging out…' : 'Log out' }}</button>
                <p v-if="appVersion" class="account-menu-version">Version {{ appVersion }}</p>
              </div>
            </details>
          </nav>
        </div>
        <p v-if="logoutError" class="workspace-run-status" role="alert">{{ logoutError }}</p>
        <nav v-if="isRent" class="workspace-tabs" aria-label="Rent workspace">
          <RouterLink to="/rent" :aria-current="tab === 'rent' ? 'page' : undefined">Listings</RouterLink>
          <RouterLink to="/rent-pipeline" :aria-current="tab === 'rent-pipeline' ? 'page' : undefined">Pipeline</RouterLink>
          <RouterLink class="workspace-search-action" to="/rent?settings=open" aria-haspopup="dialog">Search settings</RouterLink>
        </nav>
        <nav v-else-if="['listings', 'lists', 'pipeline'].includes(tab)" class="workspace-tabs" aria-label="Buy workspace">
          <RouterLink to="/active" :aria-current="tab === 'listings' && !isNew ? 'page' : undefined">Listings</RouterLink>
          <RouterLink to="/active?triage=new" :aria-current="isNew ? 'page' : undefined">New<span v-if="newPropertyCount" class="count-badge">{{ newPropertyCount }}</span></RouterLink>
          <RouterLink to="/lists" :aria-current="tab === 'lists' ? 'page' : undefined">Saved lists</RouterLink>
          <RouterLink to="/pipeline" :aria-current="tab === 'pipeline' ? 'page' : undefined">Pipeline</RouterLink>
          <button type="button" class="workspace-search-action" aria-haspopup="dialog" @click="buySettings.open()">Search settings</button>
        </nav>
        <div v-if="activeSearches.length" class="workspace-run-status" role="status">
          <RouterLink v-for="search in activeSearches" :key="search.transaction" :to="search.transaction === 'rent' ? '/rent' : '/active'">
            {{ search.transaction === 'rent' ? 'Rent search' : 'Buy search' }}
            {{ search.queued ? `queued, position ${search.queue_position}` : 'running' }}
          </RouterLink>
        </div>
      </header>
      <HelpModal v-if="showHelp" :version="appVersion" @close="showHelp = false" />
      <main id="main-content" class="tab-content" tabindex="-1">
        <HomeView v-if="tab === 'home'" :collection-state="runningSearch" />
        <Listings v-else-if="tab === 'listings'" :username="username" :collection-state="collectionState" :initial-sort="route.query.sort === 'score' ? 'score' : 'lastUpdated'" :triage-filter="typeof route.query.triage === 'string' ? route.query.triage : 'all'" />
        <RentSearch v-else-if="tab === 'rent' || tab === 'rent-pipeline'" :username="username" :collection-state="rentCollectionState" @progress="publishRentProgress" :show-pipeline="tab === 'rent-pipeline'" />
        <Alerts v-else-if="tab === 'alerts'" @alerts-cleared="loadNewPropertyCount" />
        <Lists v-else-if="tab === 'lists'" />
        <Pipeline v-else-if="tab === 'pipeline'" />
        <Manage v-else-if="tab === 'manage'" :collection-state="runningSearch" :is-admin="isAdmin" :initial-section="route.path === '/settings' || route.query.section === 'settings' ? 'settings' : 'tools'" />
      </main>
    </div>
    <nav class="bottom-nav" aria-label="Home and workspaces">
      <RouterLink to="/home" :aria-current="tab === 'home' ? 'page' : undefined">Home</RouterLink>
      <RouterLink to="/active" :aria-current="!isRent && ['listings', 'lists', 'pipeline'].includes(tab) ? 'page' : undefined">Buy</RouterLink>
      <RouterLink to="/rent" :aria-current="isRent ? 'page' : undefined">Rent</RouterLink>
      <RouterLink to="/alerts" :aria-current="tab === 'alerts' ? 'page' : undefined">Alerts<span v-if="unreadAlertCount" class="count-badge" :aria-label="`${unreadAlertCount} unread`">{{ unreadAlertCount }}</span></RouterLink>
    </nav>
  </div>
</template>
