<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { api } from '../api.js'

type BriefSummary = {
  active_count: number
  new_count: number
  changed_count: number
  follow_up_count: number
  review_count: number
  unread_alert_count: number
}

const dashboardApi = api as { getBriefSummary: () => Promise<BriefSummary> }

const props = withDefaults(defineProps<{
  collectionState?: { alive?: boolean }
}>(), {
  collectionState: () => ({ alive: false }),
})

const summary = ref<BriefSummary | null>(null)
const loading = ref(true)
const error = ref('')

const reviewCount = computed(() => summary.value?.review_count ?? 0)
const unreadAlertCount = computed(() => summary.value?.unread_alert_count ?? 0)
const runLabel = computed(() => props.collectionState.alive ? 'Collection is running' : 'Ready for a new search')

const actionCards = computed(() => [
  { key: 'new', label: 'New today', count: summary.value?.new_count ?? 0, href: '/active?triage=new', action: 'Review new' },
  { key: 'changed', label: 'Changed', count: summary.value?.changed_count ?? 0, href: '/active?triage=changed', action: 'Review changes' },
  { key: 'follow-up', label: 'Follow-ups', count: summary.value?.follow_up_count ?? 0, href: '/active?triage=follow-up', action: 'Open follow-ups' },
  { key: 'review', label: 'To review', count: reviewCount.value, href: '/active?sort=score', action: 'Open review queue' },
])

async function loadDashboard() {
  loading.value = true
  error.value = ''
  try {
    summary.value = await dashboardApi.getBriefSummary()
  } catch (loadError: unknown) {
    error.value = loadError instanceof Error ? loadError.message : 'Could not load your property brief.'
  } finally {
    loading.value = false
  }
}

onMounted(loadDashboard)
</script>

<template>
  <main class="home-dashboard">
    <header class="home-hero">
      <div>
        <h1>Your property search</h1>
        <p class="home-intro">A focused view of the listings that changed, arrived, or need a follow-up.</p>
      </div>
      <div :class="['home-run-status', { running: collectionState.alive }]" role="status">
        <span class="home-status-dot" aria-hidden="true" />
        <span>{{ runLabel }}</span>
      </div>
    </header>

    <section class="home-rent" aria-labelledby="home-rent-heading">
      <div>
        <h2 id="home-rent-heading">Looking for a rental?</h2>
        <p>Search rental listings by location and monthly budget.</p>
      </div>
      <RouterLink class="home-rent-link" to="/rent">Find rentals <span aria-hidden="true">→</span></RouterLink>
    </section>

    <div v-if="error" class="home-error" role="alert">{{ error }}</div>

    <div v-if="loading" class="home-loading" role="status" aria-live="polite">
      <span class="home-loading-spinner" aria-hidden="true" />
      <span>Loading your property stats…</span>
    </div>

    <section class="home-summary" aria-label="Property summary">
      <div class="home-summary-total">
        <span class="home-summary-value">{{ loading || error ? '—' : summary?.active_count ?? 0 }}</span>
        <span class="home-summary-label">active properties</span>
      </div>
      <RouterLink class="home-summary-link" to="/active">Open all listings</RouterLink>
    </section>

    <section class="home-actions" aria-label="Triage actions">
      <article v-for="card in actionCards" :key="card.key" class="home-action-card" :class="`home-action-${card.key}`">
        <div class="home-action-topline">
          <span class="home-action-label"><span class="home-action-marker" aria-hidden="true" />{{ card.label }}</span>
          <span class="home-action-count">{{ loading || error ? '—' : card.count }}</span>
        </div>
        <RouterLink class="home-action-link" :to="card.href">{{ card.action }} <span aria-hidden="true">→</span></RouterLink>
      </article>
    </section>

    <section class="home-next-step">
      <div>
        <h2 v-if="error">Your review queue is unavailable</h2>
        <h2 v-else>{{ reviewCount ? `${reviewCount} properties are waiting for your decision` : 'Your review queue is clear' }}</h2>
        <p v-if="error">The property summary could not be loaded. Try again to see your latest counts.</p>
        <p v-else-if="reviewCount">Start with the highest-priority listings, then move them into your buying pipeline.</p>
        <p v-else>Run a new collection or check your follow-ups to keep momentum.</p>
      </div>
      <button v-if="error" class="home-primary-action" type="button" @click="loadDashboard">Try again</button>
      <RouterLink v-else class="home-primary-action" :to="reviewCount ? '/active?sort=score' : '/active'">{{ reviewCount ? 'Start reviewing' : 'View listings' }}</RouterLink>
    </section>

    <section class="home-footer-row">
      <div class="home-footer-note">
        <span class="home-footer-number">{{ unreadAlertCount }}</span>
        <span><strong>{{ unreadAlertCount ? 'unread alerts' : 'No unread alerts' }}</strong><br />Changes worth checking are collected here.</span>
      </div>
      <RouterLink class="home-secondary-action" to="/alerts">Open alerts</RouterLink>
    </section>
  </main>
</template>

<style scoped>
.home-dashboard { max-width: 1120px; margin: 0 auto; padding: 0.5rem 0 2rem; }
.home-hero { display: flex; justify-content: space-between; align-items: flex-start; gap: 2rem; padding: 1.25rem 0 2rem; }
.home-hero h1 { max-width: 620px; color: #101828; font-size: clamp(1.6rem, 2.4vw, 2rem); line-height: 1.15; letter-spacing: -0.025em; font-weight: 700; }
.home-intro { max-width: 560px; color: #667085; font-size: 1rem; line-height: 1.55; margin-top: 0.9rem; }
.home-run-status { display: inline-flex; align-items: center; gap: 0.5rem; flex-shrink: 0; color: #475467; background: #fff; border: 1px solid #e4e7ec; border-radius: 999px; padding: 0.55rem 0.8rem; font-size: 0.78rem; }
.home-run-status.running { color: #047857; border-color: #a7f3d0; background: #ecfdf3; }
.home-status-dot { width: 0.5rem; height: 0.5rem; background: #98a2b3; border-radius: 50%; }
.running .home-status-dot { background: #10b981; box-shadow: 0 0 0 4px rgba(16, 185, 129, 0.14); }
.home-rent { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: .75rem 1rem; margin-bottom: 1.25rem; padding: 1rem; border: 1px solid #E5B6CE; border-radius: 10px; background: #FFF4F9; color: #4A102A; }
.home-rent h2 { font-size: 1.05rem; line-height: 1.3; }
.home-rent p { font-size: .85rem; margin-top: .25rem; }
.home-rent-link { display: inline-flex; align-items: center; gap: .5rem; min-height: 44px; padding: .5rem 1rem; border-radius: 7px; background: #7A1745; color: #fff; font-weight: 700; text-decoration: none; }
.home-rent-link:hover { background: #631137; }
.home-rent-link:focus-visible { outline: 2px solid currentColor; outline-offset: -4px; }
:global(html.theme-vlaams) .home-rent { border-color: #726016; background: #26210E; color: #F7E8A6; }
:global(html.theme-vlaams) .home-rent-link { background: #F5C400; color: #171300; }
.home-error { color: #b42318; background: #fef3f2; border: 1px solid #fecdca; border-radius: 8px; padding: 0.75rem 1rem; margin-bottom: 1rem; }
.home-loading { display: flex; align-items: center; gap: 0.55rem; color: #667085; font-size: 0.82rem; padding: 0.15rem 0 0.65rem; }
.home-loading-spinner { width: 0.95rem; height: 0.95rem; flex: 0 0 auto; border: 2px solid #F0C4D8; border-top-color: #E83E8C; border-radius: 50%; animation: home-loading-spin 0.75s linear infinite; }
@keyframes home-loading-spin { to { transform: rotate(360deg); } }
@media (prefers-reduced-motion: reduce) { .home-loading-spinner { animation: none; border-top-color: #F0C4D8; border-right-color: #E83E8C; } }
.home-summary { display: flex; align-items: center; justify-content: space-between; gap: 1rem; border-top: 1px solid #e4e7ec; border-bottom: 1px solid #e4e7ec; padding: 1rem 0; }
.home-summary-total { display: flex; align-items: baseline; gap: 0.55rem; }
.home-summary-value { color: #101828; font-size: 1.55rem; font-weight: 700; letter-spacing: -0.03em; }
.home-summary-label { color: #667085; font-size: 0.85rem; }
.home-summary-link, .home-action-link, .home-secondary-action { color: #b02a6f; font-size: 0.8rem; font-weight: 700; text-decoration: none; }
.home-summary-link:hover, .home-action-link:hover, .home-secondary-action:hover { color: #8e2058; text-decoration: underline; }
.home-actions { display: grid; grid-template-columns: repeat(4, 1fr); gap: 0.75rem; margin: 1rem 0 2rem; }
.home-action-card { min-height: 132px; display: flex; flex-direction: column; justify-content: space-between; background: #fff; border: 1px solid #e4e7ec; border-radius: 12px; padding: 1rem; }
.home-action-topline { display: flex; align-items: flex-start; justify-content: space-between; gap: 0.5rem; }
.home-action-label { display: inline-flex; align-items: center; gap: 0.45rem; color: #667085; font-size: 0.78rem; font-weight: 600; }
.home-action-marker { width: 0.45rem; height: 0.45rem; border-radius: 50%; background: #E83E8C; }
.home-action-changed .home-action-marker { background: #DC6803; }
.home-action-follow-up .home-action-marker { background: #2563EB; }
.home-action-review .home-action-marker { background: #667085; }
.home-action-count { color: #101828; font-size: 2rem; font-weight: 700; line-height: 1; }
.home-action-link { align-self: flex-start; }
.home-next-step { display: flex; justify-content: space-between; align-items: center; gap: 2rem; background: #4a102a; color: #fff; border-radius: 10px; padding: 1.5rem 1.75rem; }
.home-next-step h2 { max-width: 600px; font-size: 1.3rem; line-height: 1.2; letter-spacing: -0.02em; }
.home-next-step p { color: rgba(255,255,255,0.78); font-size: 0.85rem; line-height: 1.5; margin-top: 0.45rem; }
.home-primary-action { flex-shrink: 0; border: 0; color: #fff; background: #E83E8C; border-radius: 7px; padding: 0.7rem 1rem; font-family: inherit; font-size: 0.8rem; font-weight: 700; text-decoration: none; cursor: pointer; }
.home-primary-action:hover { background: #D63384; }
.home-primary-action:focus-visible { outline: 2px solid #fff; outline-offset: 3px; }
.home-footer-row { display: flex; justify-content: space-between; align-items: center; gap: 1rem; padding: 1.25rem 0; }
.home-footer-note { display: flex; align-items: center; gap: 0.75rem; color: #667085; font-size: 0.78rem; line-height: 1.45; }
.home-footer-note strong { color: #344054; }
.home-footer-number { color: #101828; font-size: 1.4rem; font-weight: 700; }
@media (max-width: 760px) {
  .home-hero { flex-direction: column; gap: 1rem; }
  .home-actions { grid-template-columns: repeat(2, 1fr); }
  .home-next-step { align-items: flex-start; flex-direction: column; }
}
@media (max-width: 460px) {
  .home-actions { grid-template-columns: 1fr; }
  .home-summary, .home-footer-row { align-items: flex-start; flex-direction: column; }
}
</style>
