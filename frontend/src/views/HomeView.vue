<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { api } from '../api.js'
import TopPicks from '../components/TopPicks.vue'

type Automation = { enabled: boolean; interval_days: number; run_at: string; next_run_at: string | null; last_run_at: string | null }
type LastRun = { status: string; finished_at: string | null; new_matches: number | null }
type Workspace = {
  active_count: number; new_count: number; changed_count: number; follow_up_count: number; review_count: number
  automation: Automation; last_run: LastRun | null
}
type Today = { unread_alert_count: number; workspaces: { sale: Workspace; rent: Workspace } }

const todayApi = api as { getToday: () => Promise<Today>; getNotifications: () => Promise<{ telegram_chat_id?: string | null }> }

const props = withDefaults(defineProps<{ collectionState?: { alive?: boolean } }>(), {
  collectionState: () => ({ alive: false }),
})

const today = ref<Today | null>(null)
const loading = ref(true)
const error = ref('')
const telegramConnected = ref(false)

const panels = computed(() => {
  const data = today.value
  if (!data?.workspaces) return []
  return [
    {
      key: 'sale', name: 'Buy', workspace: data.workspaces.sale, open: '/active', settings: '/active?settings=open',
      links: [
        { label: 'Changed', count: data.workspaces.sale.changed_count, to: '/active?triage=changed' },
        { label: 'Follow-ups due', count: data.workspaces.sale.follow_up_count, to: '/active?triage=follow-up' },
        { label: 'To review', count: data.workspaces.sale.review_count, to: '/active?sort=score' },
      ],
      newTo: '/active?triage=new',
    },
    {
      key: 'rent', name: 'Rent', workspace: data.workspaces.rent, open: '/rent', settings: '/rent?settings=open',
      links: [
        { label: 'Follow-ups due', count: data.workspaces.rent.follow_up_count, to: '/rent-pipeline' },
        { label: 'To review', count: data.workspaces.rent.review_count, to: '/rent' },
      ],
      newTo: '/rent',
    },
  ]
})

// First-run checklist: shown until the first listings arrive.
const firstRun = computed(() => {
  const w = today.value?.workspaces
  return !!w && w.sale.active_count + w.rent.active_count === 0
})
const steps = computed(() => {
  const w = today.value?.workspaces
  if (!w) return []
  const ran = !!(w.sale.last_run || w.rent.last_run)
  return [
    { key: 'search', label: 'Set your search filters', hint: 'Budget, postcodes and portals', to: '/active?settings=open', done: ran },
    { key: 'run', label: 'Run your first search', hint: 'Choose Save and run search in Search settings', to: '/active?settings=open', done: ran },
    { key: 'schedule', label: 'Turn on automatic search', hint: 'Daily or every 2 days', to: '/active?settings=open', done: w.sale.automation.enabled || w.rent.automation.enabled },
    { key: 'telegram', label: 'Connect Telegram', hint: 'Get new matches on your phone', to: '/manage', done: telegramConnected.value },
  ]
})

function when(value: string | null) {
  return value ? new Date(value).toLocaleString('en-GB', { weekday: 'short', day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit', hour12: false }) : ''
}

function schedule(a: Automation) {
  if (!a.enabled) return 'Automatic search is off.'
  const every = a.interval_days === 1 ? 'every day' : 'every 2 days'
  const next = a.next_run_at && new Date(a.next_run_at).getTime() > Date.now() ? `Next run ${when(a.next_run_at)}.` : 'Next run is due now.'
  return `Searches ${every} at ${a.run_at}. ${next}`
}

function lastRun(run: LastRun | null) {
  if (!run) return 'No search has finished yet.'
  const at = when(run.finished_at)
  if (run.status === 'error') return `The last search failed (${at}).`
  if (run.status === 'cancelled') return `The last search was stopped (${at}).`
  const found = run.new_matches ?? 0
  return `Last search found ${found} new ${found === 1 ? 'match' : 'matches'} (${at}).`
}

async function load() {
  loading.value = true
  error.value = ''
  try {
    today.value = await todayApi.getToday()
    todayApi.getNotifications().then(n => { telegramConnected.value = !!n?.telegram_chat_id }).catch(() => {})
  } catch {
    error.value = 'Could not load today’s summary.'
  } finally {
    loading.value = false
  }
}

onMounted(load)
</script>

<template>
  <main class="today">
    <header class="today-header">
      <h1>Today</h1>
      <div :class="['today-run', { running: props.collectionState.alive }]" role="status">
        <span class="today-run-dot" aria-hidden="true" />
        {{ props.collectionState.alive ? 'A search is running' : 'No search running' }}
      </div>
    </header>

    <div v-if="error" class="home-error" role="alert">
      {{ error }} <button type="button" class="btn btn-secondary" @click="load">Try again</button>
    </div>
    <p v-else-if="loading" class="today-loading" role="status">Loading…</p>

    <template v-else-if="today">
      <section v-if="firstRun" class="today-start" aria-label="Get started">
        <h2>Get started</h2>
        <ol>
          <li v-for="step in steps" :key="step.key" :class="{ done: step.done }">
            <span class="today-start-mark" aria-hidden="true">{{ step.done ? '✓' : '' }}</span>
            <RouterLink :to="step.to"><strong>{{ step.label }}</strong><small>{{ step.hint }}</small></RouterLink>
          </li>
        </ol>
      </section>

      <section v-if="today.unread_alert_count" class="today-alerts" aria-label="Alerts">
        <p class="today-alerts-count">{{ today.unread_alert_count }}</p>
        <p class="today-alerts-text">
          <strong>{{ today.unread_alert_count === 1 ? 'unread alert' : 'unread alerts' }}</strong>
          <span>{{ today.unread_alert_count ? 'New matches and price changes are waiting.' : 'Nothing new since you last looked.' }}</span>
        </p>
        <RouterLink class="today-alerts-link" to="/alerts">Open alerts</RouterLink>
      </section>
      <p v-else class="today-quiet">No unread alerts. <RouterLink to="/alerts">See past alerts</RouterLink></p>

      <TopPicks />
      <div class="today-panels">
        <section v-for="panel in panels" :key="panel.key" :class="['today-panel', `today-panel-${panel.key}`]" :aria-label="`${panel.name} workspace`">
          <header>
            <h2>{{ panel.name }}</h2>
            <RouterLink :to="panel.open">Open {{ panel.name.toLowerCase() }} listings</RouterLink>
          </header>
          <p v-if="!panel.workspace.active_count" class="today-empty-panel">
            No {{ panel.name.toLowerCase() }} listings yet.
            <RouterLink :to="panel.settings">Set up {{ panel.name }} search</RouterLink>
          </p>
          <RouterLink v-if="panel.workspace.active_count" class="today-new" :to="panel.newTo">
            <span class="today-new-count">{{ panel.workspace.new_count }}</span>
            <span>new in the last 24 hours<br /><small>{{ panel.workspace.active_count }} active in total</small></span>
          </RouterLink>
          <ul v-if="panel.workspace.active_count" class="today-links">
            <li v-for="item in panel.links" :key="item.label">
              <RouterLink :to="item.to"><span>{{ item.label }}</span><strong>{{ item.count }}</strong></RouterLink>
            </li>
          </ul>
          <p class="today-schedule">{{ schedule(panel.workspace.automation) }}
            <RouterLink v-if="!panel.workspace.automation.enabled" :to="panel.settings">Set up</RouterLink>
          </p>
          <p class="today-last">{{ lastRun(panel.workspace.last_run) }}</p>
        </section>
      </div>
    </template>
  </main>
</template>

<style scoped>
.today { padding: 0 0 2rem; }
.today-header { display: flex; align-items: center; justify-content: space-between; gap: 1rem; margin-bottom: var(--space-3); }

.today-run { display: inline-flex; align-items: center; gap: .5rem; padding: .4rem .8rem; border: 1px solid var(--line); border-radius: 999px; background: #fff; color: var(--text-1b); }
.today-run.running { border-color: #a7f3d0; background: #ecfdf3; color: #047857; }
.today-run-dot { width: .5rem; height: .5rem; border-radius: 50%; background: var(--text-3); }
.running .today-run-dot { background: #10b981; }
.today-loading { color: var(--text-2); }
.today-alerts { display: grid; grid-template-columns: auto 1fr auto; align-items: center; gap: 1rem; padding: 1.1rem 1.4rem; margin-bottom: 1rem; background: #500424; color: #fff; border-radius: var(--radius-lg); }
.today-alerts-count { font-size: 3rem; font-weight: 700; line-height: 1; letter-spacing: -.03em; }
.today-alerts-text { display: grid; gap: .15rem; }
.today-alerts-text span { color: rgba(255,255,255,.78); }
.today-alerts-link { padding: .65rem 1rem; border-radius: var(--radius-sm); background: var(--accent); color: #fff; font-weight: 700; text-decoration: none; }
.today-alerts-link:hover { background: #6D1D3A; }
.today-alerts-link:focus-visible, .today a:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
.today-empty-panel { color: var(--text-2); font-size: .95rem; }
.today-panels { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 1rem; }
.today-panel { display: grid; align-content: start; gap: .85rem; padding: 1.1rem; background: #fff; border: 1px solid var(--line); border-radius: var(--radius-lg); }
.today-panel header { display: flex; align-items: baseline; justify-content: space-between; gap: .5rem; }
.today-panel h2 { font-size: 1.2rem; }
.today-panel a { color: #6D1D3A; font-weight: 600; }
.today-new { display: flex; align-items: center; gap: .9rem; padding: .8rem 1rem; border-radius: var(--radius-md); background: #FDECF4; color: var(--ink) !important; text-decoration: none; }
.today-new small { color: var(--text-2); font-weight: 400; }
.today-new-count { font-size: 2.4rem; font-weight: 700; line-height: 1; }
.today-links { list-style: none; display: grid; margin: 0; padding: 0; }
.today-links a { display: flex; justify-content: space-between; padding: .55rem 0; border-top: 1px solid var(--line); color: var(--ink); text-decoration: none; font-weight: 400; }
.today-links a:hover span { text-decoration: underline; }
.today-schedule, .today-last { color: var(--text-1b); }
.today-last { color: var(--text-2); }
.home-error { padding: .75rem 1rem; border: 1px solid #fecdca; border-radius: var(--radius-md); background: #fef3f2; color: #b42318; }
@media (max-width: 760px) {
  .today-panels { grid-template-columns: 1fr; }
  .today-alerts { grid-template-columns: auto 1fr; }
  .today-alerts-link { grid-column: 1 / -1; text-align: center; min-height: 44px; display: flex; align-items: center; justify-content: center; }
}
.today-start { padding: 1rem 1.25rem; margin-bottom: 1rem; border: 1px solid var(--line); border-radius: var(--radius-lg); background: #fff; }
.today-start h2 { margin-bottom: .5rem; font-size: 1.05rem; }
.today-start ol { display: grid; gap: .35rem; list-style: none; margin: 0; padding: 0; }
.today-start li { display: flex; align-items: center; gap: .75rem; }
.today-start li a { display: grid; text-decoration: none; color: var(--ink); }
.today-start li small { color: var(--text-2); }
.today-start li.done strong { color: var(--text-2); text-decoration: line-through; }
.today-start-mark { display: inline-flex; align-items: center; justify-content: center; width: 1.4rem; height: 1.4rem; border: 2px solid var(--line); border-radius: 50%; color: #fff; font-size: .8rem; flex-shrink: 0; }
.today-start li.done .today-start-mark { border-color: var(--good); background: var(--good); }
.today-quiet { margin-bottom: 1rem; color: var(--text-2); }
</style>
