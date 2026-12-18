<script setup>
import { ref, computed, inject, onMounted, watch, nextTick } from 'vue'
import { api } from '../api.js'
import { formatListingAddress, formatListingDate, listingAge, listingImages, longOnMarket } from '../views/listingUtils.js'
import MapView from './MapView.vue'
import PhotoCarousel from './PhotoCarousel.vue'
import { formatScorePoints, scoreBand, scoreComponentRows } from '../views/scorePresentation.js'

const props = defineProps(['listing'])
const emit = defineEmits(['updated'])

// Overview shows facts, score and location; Pipeline & notes shows contact tracking.
const detailTab = ref('overview')
watch(() => props.listing?.url, () => { detailTab.value = 'overview' })
const nearbyListings = inject('nearbyListings', null)
const hasCoordinates = computed(() => Number.isFinite(Number(props.listing?.latitude)) && props.listing?.latitude !== null && props.listing?.latitude !== '' && Number.isFinite(Number(props.listing?.longitude)) && props.listing?.longitude !== null && props.listing?.longitude !== '')
const mapListings = computed(() => {
  const near = nearbyListings?.value || []
  return near.some(item => item.url === props.listing.url) ? near : [props.listing, ...near]
})

const EPC_COLORS = {
  'A++': '#006B3C', 'A+': '#006B3C', 'A': '#006B3C',
  'B': '#2D8A4E', 'C': '#7AB648',
  'D': '#F5C400', 'E': '#F0A500',
  'F': '#D93E1F', 'G': '#9B1B0E',
}

const imageIdx = ref(0)
const modalOpen = ref(false)
const descriptionExpanded = ref(false)
const changes = ref([])
const interactions = ref([])
const workflow = ref({ status: 'New', contact_date: '', next_follow_up_date: '', agent_name: '', agent_phone: '', agent_email: '', offer_amount: null, rating: null })
const workflowSaving = ref(false)
const interactionKind = ref('call')
const interactionNote = ref('')
const interactionFollowUp = ref('')
const interactionSaving = ref(false)
const interactionError = ref('')
const contactCopied = ref(false)
const detailHoverRating = ref(0)

async function loadChanges() {
  try { changes.value = (await api.getListingChanges(props.listing.source, props.listing.source_listing_id)).changes || [] } catch { changes.value = [] }
}

onMounted(loadChanges)
watch(() => props.listing.source + ':' + props.listing.source_listing_id, loadChanges)

async function loadInteractions() {
  try { interactions.value = await api.getInteractions(props.listing.source, props.listing.source_listing_id) } catch { interactions.value = [] }
}

onMounted(loadInteractions)
watch(() => props.listing.source + ':' + props.listing.source_listing_id, loadInteractions)

async function loadWorkflow() {
  try { workflow.value = { ...workflow.value, ...(await api.getWorkflow(props.listing.source, props.listing.source_listing_id)) } } catch {}
  if (!workflow.value.agent_name) workflow.value.agent_name = props.listing.agent_name || ''
  if (!workflow.value.agent_phone) workflow.value.agent_phone = props.listing.agent_phone || ''
  if (!workflow.value.agent_email) workflow.value.agent_email = props.listing.agent_email || ''
}

async function saveWorkflow() {
  workflowSaving.value = true
  try { workflow.value = await api.saveWorkflow(props.listing.source, props.listing.source_listing_id, workflow.value); emit('updated') } catch {}
  workflowSaving.value = false
}

async function logInteraction() {
  if (!interactionNote.value.trim()) return
  interactionSaving.value = true
  interactionError.value = ''
  try {
    const interaction = await api.addInteraction(props.listing.source, props.listing.source_listing_id, {
      kind: interactionKind.value,
      note: interactionNote.value.trim(),
      next_follow_up_date: interactionFollowUp.value || null,
    })
    interactions.value = [interaction, ...interactions.value]
    if (interactionFollowUp.value && workflow.value.next_follow_up_date !== interactionFollowUp.value) {
      workflow.value = await api.saveWorkflow(props.listing.source, props.listing.source_listing_id, { ...workflow.value, next_follow_up_date: interactionFollowUp.value })
      emit('updated')
    }
    interactionNote.value = ''
    interactionFollowUp.value = ''
  } catch {
    interactionError.value = 'Could not save this interaction.'
  }
  interactionSaving.value = false
}

async function prepareInteraction(kind) {
  interactionKind.value = kind
  await nextTick()
  document.querySelector('.interaction-note')?.focus()
}

async function copyContact() {
  const details = [agentName.value, agentPhone.value, agentEmail.value].filter(Boolean).join(' · ')
  if (!details || !navigator.clipboard) return
  await navigator.clipboard.writeText(details)
  contactCopied.value = true
  setTimeout(() => { contactCopied.value = false }, 2000)
}

const agentName = computed(() => workflow.value.agent_name || props.listing.agent_name)
const agentPhone = computed(() => workflow.value.agent_phone || props.listing.agent_phone)
const agentEmail = computed(() => workflow.value.agent_email || props.listing.agent_email)
const missingCoreFieldLabels = computed(() => {
  const labels = { price: 'price', postcode: 'postcode', property_type: 'property type', surface_area: 'living area', bedrooms: 'bedrooms', epc_score: 'EPC', url: 'source link' }
  return (props.listing._data_completeness?.missing || []).map(field => labels[field] || field)
})
const marketComparisonVariance = computed(() => {
  const difference = props.listing._market_comparison?.difference_percent
  if (difference === null || difference === undefined) return ''
  return difference === 0 ? 'At' : `${Math.abs(difference).toFixed(1)}% ${difference < 0 ? 'below' : 'above'}`
})

const agentMailto = computed(() => {
  const email = agentEmail.value
  if (!email) return null
  const address = formatListingAddress(props.listing)
  const price = props.listing.price ? `€${Math.round(props.listing.price).toLocaleString('nl-BE')}${props.listing.transaction_type === 'rent' ? ' / maand' : ''}` : ''
  const subject = `${props.listing.transaction_type === "rent" ? "Te huur" : "Te koop"} - ${address}`
  const body = [
    `Goedag,`,
    ``,
    `Ik ben geïnteresseerd in uw eigendom ${props.listing.transaction_type === "rent" ? "te huur" : "te koop"} aan ${address}${price ? ` (${price})` : ''}.`,
    props.listing.url ? `${props.listing.url}` : '',
    ``,
    `Zou het mogelijk zijn een afspraak te maken voor een bezichtiging?`,
    ``,
    `Met vriendelijke groeten,`,
  ].filter(line => line !== null).join('\n')
  return `mailto:${email}?subject=${encodeURIComponent(subject)}&body=${encodeURIComponent(body)}`
})

onMounted(loadWorkflow)
watch(() => props.listing.source + ':' + props.listing.source_listing_id, loadWorkflow)

const note = ref(props.listing._note || '')
const noteSaving = ref(false)
const noteSaved = ref(false)
let noteSaveTimer = null

async function loadNote() {
  try { note.value = (await api.getNote(props.listing.source, props.listing.source_listing_id)).note || '' } catch {}
}

async function saveNote() {
  noteSaving.value = true
  try {
    await api.saveNote(props.listing.source, props.listing.source_listing_id, note.value)
    noteSaved.value = true
    setTimeout(() => { noteSaved.value = false }, 1500)
  } catch {}
  noteSaving.value = false
}

function scheduleNoteSave() {
  clearTimeout(noteSaveTimer)
  noteSaveTimer = setTimeout(saveNote, 800)
}

onMounted(loadNote)
watch(() => props.listing.source + ':' + props.listing.source_listing_id, loadNote)

const images = computed(() => listingImages(props.listing))

// Rescrape just this listing: facts update and any new photos are added when the run finishes.
const refreshState = ref('idle')
const refreshMessage = ref('')
let refreshTimer = null
async function refreshFromPortal() {
  const l = props.listing
  refreshState.value = 'starting'
  refreshMessage.value = ''
  clearTimeout(refreshTimer)
  try {
    await api.startSelectedRun([{ source: l.source, source_listing_id: String(l.source_listing_id), url: l.url }], l.transaction_type === 'rent')
    refreshState.value = 'started'
    refreshMessage.value = 'Refreshing from the portal. New details and photos appear here when it finishes.'
    refreshTimer = setTimeout(() => { refreshMessage.value = '' }, 8000)
  } catch (error) {
    refreshState.value = 'error'
    refreshMessage.value = /already|running|queued/i.test(error?.message || '')
      ? 'A search is already running. Try again when it finishes.'
      : "Couldn't start the refresh. Try again."
  }
}
watch(() => props.listing.url, () => { refreshState.value = 'idle'; refreshMessage.value = ''; clearTimeout(refreshTimer) })

// The map stays folded under the photos until asked for; the choice is remembered.
const MAP_OPEN_KEY = 'detailMapOpen'
const mapOpen = ref(readMapOpen())
function readMapOpen() {
  try { return localStorage.getItem(MAP_OPEN_KEY) === '1' } catch { return false }
}
function toggleMap() {
  mapOpen.value = !mapOpen.value
  try { localStorage.setItem(MAP_OPEN_KEY, mapOpen.value ? '1' : '0') } catch {}
}
watch(() => props.listing.url, () => { imageIdx.value = 0; modalOpen.value = false })

// Keep the active thumbnail visible as the photo changes.
const thumbStrip = ref(null)
watch(imageIdx, async idx => {
  await nextTick()
  thumbStrip.value?.children?.[idx]?.scrollIntoView?.({ block: 'nearest', inline: 'nearest', behavior: 'smooth' })
})

// Full-screen viewer: focus moves in on open and back to the photo on close.
const viewer = ref(null)
let viewerReturnFocus = null
async function openViewer() {
  viewerReturnFocus = document.activeElement
  modalOpen.value = true
  await nextTick()
  viewer.value?.querySelector('.photo-carousel')?.focus()
}
function closeViewer() {
  modalOpen.value = false
  viewerReturnFocus?.focus?.()
}

const mapsUrl = computed(() => {
  const l = props.listing
  if (l.latitude && l.longitude)
    return `https://www.google.com/maps?q=${l.latitude},${l.longitude}`
  const query = [l.street, l.city, l.postcode, 'Belgium'].filter(Boolean).join(' ')
  return `https://www.google.com/maps/search/${encodeURIComponent(query)}`
})

function fmtPrice(p) {
  if (p === null || p === undefined || p === '') return '—'
  if (typeof p === 'string') {
    const text = p.trim()
    if (!text) return '—'
    const numeric = Number(text)
    return Number.isFinite(numeric) ? '€' + Math.round(numeric).toLocaleString('nl-BE') : text
  }
  if (!Number.isFinite(Number(p))) return String(p)
  return '€' + Math.round(Number(p)).toLocaleString('nl-BE')
}

function hasFactValue(value) {
  return value !== null && value !== undefined && !(typeof value === 'string' && !value.trim())
}

function formatBoolean(value, positive = 'Yes', negative = 'No') {
  return value ? positive : negative
}

function formatArea(value) {
  return `${value} m²`
}

function formatEpcValue(value) {
  return typeof value === 'number' ? `${value} kWh/m²/year` : String(value)
}

function makeFact(label, source, value = source, extra = {}) {
  return hasFactValue(source) ? { label, value, ...extra } : null
}

const contactStatus = computed(() => ({
  available: 'Contact available',
  unavailable: 'Contact unavailable',
  requires_login: 'Requires login',
  reveal_failed: 'Contact reveal failed',
}[props.listing.contact_status]))

const factGroups = computed(() => {
  const l = props.listing
  return [
    {
      title: 'Property',
      facts: [
        makeFact('Bathrooms', l.bathrooms),
        makeFact('Building condition', l.building_state || (l.all_property_details || {})['State building']),
        makeFact('Floor', l.floor),
        makeFact('Parking', l.parking, typeof l.parking === 'number' ? `${l.parking} spaces` : l.parking),
        makeFact('Terrace', l.terrace, typeof l.terrace === 'number' ? formatArea(l.terrace) : formatBoolean(l.terrace)),
        makeFact('Garden', l.garden, formatBoolean(l.garden)),
        makeFact('Solar panels', l.solar_panels, formatBoolean(l.solar_panels)),
        makeFact('Investment property', l.investment_property, formatBoolean(l.investment_property)),
        makeFact('New build', l.new_build, formatBoolean(l.new_build)),
      ].filter(Boolean),
    },
    {
      title: 'Energy',
      facts: [
        makeFact('EPC value', l.epc_value, formatEpcValue(l.epc_value)),
        makeFact('EPC certificate', l.epc_certificate_number),
        makeFact('Heating', l.heating_type),
        makeFact('Renovation obligation', l.renovation_obligation, formatBoolean(l.renovation_obligation, 'Required', 'Not required')),
        makeFact('Renovation year', l.renovation_year),
      ].filter(Boolean),
    },
    {
      title: 'Costs & legal',
      facts: [
        makeFact('Monthly charges', l.monthly_charges, `${fmtPrice(l.monthly_charges)} / month`),
        makeFact('Cadastral income', l.cadastral_income, fmtPrice(l.cadastral_income)),
        makeFact('P-score', l.p_score),
        makeFact('G-score', l.g_score),
      ].filter(Boolean),
    },
    {
      title: 'Agency',
      facts: [
        makeFact('Agency', l.agency_name),
        makeFact('Address', l.agency_address),
        makeFact('Website', l.agency_url, l.agency_url, { href: l.agency_url, className: 'agency-website' }),
      ].filter(Boolean),
    },
    {
      title: 'Contact',
      facts: [
        makeFact('Name', agentName.value),
        makeFact('Phone', agentPhone.value, agentPhone.value, { href: agentPhone.value ? `tel:${agentPhone.value}` : null }),
        makeFact('Email', agentEmail.value, agentEmail.value, { href: agentMailto.value }),
        makeFact('Published', formatListingDate(l.source_created_at)),
        makeFact('Source updated', formatListingDate(l.source_updated_at)),
        makeFact('Contact checked', formatListingDate(l.contact_scraped_at)),
        makeFact('Status', contactStatus.value, contactStatus.value, { className: `contact-status--${l.contact_status || 'unavailable'}` }),
      ].filter(Boolean),
    },
  ].filter(group => group.facts.length)
})

function typeLabel(type) {
  return (type || 'Property').replace(/^\w/, c => c.toUpperCase())
}

function descriptionText(listing, expanded = descriptionExpanded.value) {
  const raw = listing.description_english || listing.description || ''
  const readable = String(raw)
    .replace(/<br\s*\/?>/gi, ' ')
    .replace(/<[^>]*>/g, ' ')
    .replace(/\s+/g, ' ')
    .trim()
  return !expanded && readable.length > 1200 ? `${readable.slice(0, 1200).trimEnd()}…` : readable
}

function hasLongDescription(listing) {
  return descriptionText(listing, true).length > 1200
}

const details = computed(() => {
  const l = props.listing
  return [
    ['Postcode', l.postcode],
    ['Type', (l.property_type || '').replace(/^\w/, c => c.toUpperCase())],
    ['Portal', l.source],
    ['Built', l.construction_year],
  ].filter(([, v]) => v)
})

const listingDays = computed(() => listingAge(props.listing))
const longListing = computed(() => longOnMarket(props.listing))

watch(() => props.listing?.url, () => { descriptionExpanded.value = false })

function interactionLabel(kind) {
  return { call: 'Call', email: 'Email', message: 'Message', visit: 'Visit', status: 'Status update', other: 'Other' }[kind] || kind
}

function interactionDate(value) {
  return new Date(value).toLocaleString('en-BE', { dateStyle: 'medium', timeStyle: 'short' })
}
</script>

<template>
  <div class="detail-panel" :data-tab="detailTab">
    <div>
      <div class="detail-tabs" role="tablist" aria-label="Listing detail sections">
        <button id="detail-tab-overview" type="button" role="tab" :aria-selected="detailTab === 'overview'" aria-controls="detail-tabpanel" :tabindex="detailTab === 'overview' ? 0 : -1" @click="detailTab = 'overview'">Overview</button>
        <button id="detail-tab-pipeline" type="button" role="tab" :aria-selected="detailTab === 'pipeline'" aria-controls="detail-tabpanel" :tabindex="detailTab === 'pipeline' ? 0 : -1" @click="detailTab = 'pipeline'">Pipeline &amp; notes</button>
      </div>
      <div class="detail-header">
        <div>
          <div class="detail-kicker">Property details</div>
          <h2>{{ typeLabel(listing.property_type) }}</h2>
          <div class="detail-subtitle">{{ listing.postcode || 'Location unavailable' }} · {{ listing.source || 'Unknown portal' }}</div>
        </div>
        <div class="detail-header-actions">
          <a :href="mapsUrl" target="_blank" class="btn btn-secondary btn-sm" title="Open in Google Maps" aria-label="Open in Google Maps">📍</a>
          <button type="button" class="btn btn-secondary btn-sm detail-refresh" :disabled="refreshState === 'starting'" @click="refreshFromPortal">{{ refreshState === 'starting' ? 'Starting…' : 'Refresh from portal' }}</button>
          <a :href="listing.url" target="_blank" class="btn btn-primary btn-sm">Open on portal ↗</a>
        </div>
      </div>
      <p v-if="refreshMessage" :class="['detail-refresh-message', { 'is-error': refreshState === 'error' }]" role="status">{{ refreshMessage }}</p>
      <div v-if="agentPhone || agentEmail" class="contact-actions">
        <a v-if="agentPhone" class="btn btn-secondary btn-sm contact-phone" :href="`tel:${agentPhone}`" @click="prepareInteraction('call')">Call {{ agentName || 'agent' }}</a>
        <a v-if="agentMailto" class="btn btn-secondary btn-sm contact-email" :href="agentMailto" @click="prepareInteraction('email')">Email</a>
        <button type="button" class="btn btn-ghost btn-sm copy-contact" @click="copyContact">{{ contactCopied ? 'Copied' : 'Copy contact' }}</button>
      </div>
      <div class="detail-metrics">
        <div class="detail-metric">
          <div class="detail-metric-label">{{ listing.transaction_type === 'rent' ? 'Rent' : 'Price' }}</div>
          <div class="detail-metric-value">{{ fmtPrice(listing.price) }}{{ listing.transaction_type === 'rent' && listing.price ? ' / month' : '' }}</div>
        </div>
        <div class="detail-metric">
          <div class="detail-metric-label">Surface</div>
          <div class="detail-metric-value">{{ listing.surface_area || '?' }} m²</div>
        </div>
        <div class="detail-metric">
          <div class="detail-metric-label">Beds</div>
          <div class="detail-metric-value">{{ listing.bedrooms || '?' }}</div>
        </div>
        <div class="detail-metric">
          <div class="detail-metric-label">EPC</div>
          <div class="detail-metric-value" :style="{ color: EPC_COLORS[listing.epc_score] }">{{ listing.epc_score || '?' }}</div>
        </div>
        <div v-if="listingDays" :class="['detail-metric', { 'is-long-market': longListing }]">
          <div class="detail-metric-label">{{ listingDays.label }}</div>
          <div class="detail-metric-value">{{ listingDays.days }} {{ listingDays.days === 1 ? 'day' : 'days' }}</div>
        </div>
      </div>
      <p v-if="longListing" class="long-market-note" role="note">
        <strong>Long on the market.</strong>
        {{ longListing.listed ? 'Listed' : 'We first saw it' }} {{ longListing.days }} days ago. Ask the agent why it hasn't sold; there may be room to negotiate.
      </p>

      <div v-if="listing.transaction_type === 'rent' && listing.price" class="rental-monthly-total">
        <template v-if="listing.monthly_charges !== null && listing.monthly_charges !== undefined && listing.monthly_charges !== '' && Number.isFinite(Number(listing.monthly_charges))">
          <strong>{{ fmtPrice(Number(listing.price) + Number(listing.monthly_charges)) }} / month including reported charges</strong>
          <span>{{ fmtPrice(listing.price) }} rent + {{ fmtPrice(listing.monthly_charges) }} reported charges. Unreported utilities are not included.</span>
        </template>
        <template v-else>
          <strong>{{ fmtPrice(listing.price) }} / month rent</strong>
          <span>Charges are not reported, so the full monthly cost is unknown.</span>
        </template>
      </div>

      <div v-if="factGroups.length" class="detail-facts">
        <section v-for="group in factGroups" :key="group.title" class="detail-fact-group">
          <h3>{{ group.title }}</h3>
          <dl>
            <div v-for="fact in group.facts" :key="fact.label" class="detail-fact-row">
              <dt>{{ fact.label }}</dt>
              <dd :class="fact.className">
                <a v-if="fact.href" :href="fact.href" :class="fact.className" :target="fact.href.startsWith('http') ? '_blank' : null">{{ fact.value }}</a>
                <template v-else>{{ fact.value }}</template>
              </dd>
            </div>
          </dl>
        </section>
      </div>

      <div v-if="listing._exclusions?.length" style="background:#FFF1F3;color:#C01048;border-radius:6px;padding:0.35rem 0.75rem;font-size:0.8rem;margin-bottom:0.5rem">
        Excluded · {{ listing._exclusions.join(' · ') }}
      </div>

      <section v-if="detailTab === 'overview'" class="media-card" aria-label="Photos and location">
        <div v-if="images.length" class="detail-gallery">
          <PhotoCarousel
            v-model="imageIdx"
            class="gallery-image-button"
            :images="images"
            :alt="formatListingAddress(listing) || 'Property'"
            variant="detail"
            openable
            @open="openViewer"
          />
          <div v-if="images.length > 1" ref="thumbStrip" class="gallery-thumbs" role="group" aria-label="All photos">
            <button v-for="(image, idx) in images" :key="image" type="button" :class="['gallery-thumb', { active: idx === imageIdx }]" @click="imageIdx = idx" :aria-label="`Show photo ${idx + 1} of ${images.length}`" :aria-pressed="idx === imageIdx">
              <img :src="image" alt="" loading="lazy" decoding="async" />
            </button>
          </div>
        </div>
        <div v-else class="detail-no-photos">No photos available</div>
        <div v-if="hasCoordinates || mapsUrl" class="location-strip">
          <button v-if="hasCoordinates" class="location-toggle" type="button" :aria-expanded="mapOpen" aria-controls="detail-location-map" @click="toggleMap">
            <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 21s-6-5.3-6-11a6 6 0 1 1 12 0c0 5.7-6 11-6 11z" /><circle cx="12" cy="10" r="2.2" /></svg>
            <span class="location-toggle-text">
              <strong>{{ mapOpen ? 'Hide map' : 'Show on map' }}</strong>
              <small>{{ formatListingAddress(listing) || 'Location' }}</small>
            </span>
            <span class="location-toggle-chevron" aria-hidden="true">{{ mapOpen ? '⌃' : '⌄' }}</span>
          </button>
          <a v-if="mapsUrl" class="location-external" :href="mapsUrl" target="_blank" rel="noopener">Google Maps ↗</a>
        </div>
        <div v-if="hasCoordinates && mapOpen" id="detail-location-map" class="location-map">
          <MapView :listings="mapListings" :focus-url="listing.url" compact quiet />
        </div>
      </section>

      <div v-if="listing.description_english || listing.description" class="detail-desc">
        {{ descriptionText(listing) }}
        <button v-if="hasLongDescription(listing)" class="description-toggle" type="button" :aria-expanded="descriptionExpanded" @click="descriptionExpanded = !descriptionExpanded">
          {{ descriptionExpanded ? 'Show less' : 'Show full description' }}
        </button>
      </div>

      <section v-if="listing._score != null && Number.isFinite(Number(listing._score))" class="score-section" aria-label="Score breakdown">
        <div :class="['score-title', `score-tone-${scoreBand(listing._score)?.key || 'review'}`]">
          Score {{ Math.round(listing._score) }} / 100 · {{ scoreBand(listing._score)?.label }}
        </div>
        <p class="score-explainer">Only enabled factors with available data contribute. Missing optional data is left out and the remaining weights are rescaled.</p>
        <div v-for="component in scoreComponentRows(listing)" :key="component.key" class="score-row">
          <span>{{ component.label }}</span>
          <span :class="['score-val', { 'score-val-negative': component.points < 0 }]">{{ formatScorePoints(component.points) }}</span>
        </div>
      </section>
      <section v-if="listing._market_comparison?.available || (listing._score_weights?.market_value > 0)" class="score-section market-comparison-section">
        <div class="score-title">Asking-price context</div>
        <template v-if="listing._market_comparison?.available">
          <div class="score-row"><span>This listing</span><strong>{{ fmtPrice(listing._market_comparison.price_per_sqm) }} / m²</strong></div>
          <div class="score-row"><span>Similar-listing median</span><strong>{{ fmtPrice(listing._market_comparison.median_price_per_sqm) }} / m²</strong></div>
          <p>{{ marketComparisonVariance }} the median across {{ listing._market_comparison.count }} similar asking listings in your collection. This is asking-price context, not a sold-price valuation.</p>
        </template>
        <p v-else>Not enough similar listings in your collection yet ({{ listing._market_comparison?.count || 0 }} found; 3 required).</p>
      </section>
      <section v-if="listing._data_completeness" class="score-section data-completeness-section">
        <div class="score-title">Listing data completeness</div>
        <div>{{ listing._data_completeness.present }} of {{ listing._data_completeness.total }} core fields are provided.</div>
        <p v-if="missingCoreFieldLabels.length">Missing: {{ missingCoreFieldLabels.join(', ') }}</p>
        <p>This measures available fields, not whether the listing information is verified.</p>
      </section>

      <div v-if="listing._explanation" class="explanation-section">
        <div class="score-title">Why this property?</div>
        <p v-if="listing._explanation.decision">
          <strong>{{ listing._explanation.decision.label }}</strong>
          · {{ listing._explanation.decision.reason }}
        </p>
        <p>{{ listing._explanation.summary }}</p>
      </div>
      <div v-if="listing._commute" class="commute-section">
        <div class="score-title">Commute</div>
        <div v-if="listing._commute.available">Distance-based fit: {{ listing._commute.score }}/100</div>
        <div v-for="destination in listing._commute.destinations" :key="destination.name" class="change-row">{{ destination.name }} <span>~{{ destination.minutes }} min · {{ destination.distance_km }} km straight-line</span></div>
        <p v-if="listing._commute.available">Rough estimate from straight-line distance; it does not account for roads, transit routes, or traffic.</p>
        <div v-if="!listing._commute.available" class="purchase-unavailable">{{ listing._commute.reason }}</div>
      </div>

      <div v-if="listing.transaction_type !== 'rent'" class="purchase-estimate">
        <div class="score-title">Purchase feasibility</div>
        <template v-if="listing._purchase_estimate?.available">
          <div class="purchase-grid">
            <span>Taxes</span><strong>€{{ listing._purchase_estimate.tax.toLocaleString('nl-BE') }}</strong>
            <span>Notary + mortgage</span><strong>€{{ (listing._purchase_estimate.notary + listing._purchase_estimate.mortgage_cost).toLocaleString('nl-BE') }}</strong>
            <span>Estimated loan</span><strong>€{{ listing._purchase_estimate.estimated_loan.toLocaleString('nl-BE') }}</strong>
            <span>Own cash needed</span><strong>€{{ listing._purchase_estimate.required_cash.toLocaleString('nl-BE') }}</strong>
          </div>
          <div :class="['purchase-balance', { shortfall: listing._purchase_estimate.cash_surplus < 0 }]">
            {{ listing._purchase_estimate.cash_surplus >= 0 ? 'Cash remaining' : 'Cash shortfall' }}:
            €{{ Math.abs(listing._purchase_estimate.cash_surplus).toLocaleString('nl-BE') }}
          </div>
        </template>
        <div v-else class="purchase-unavailable">Estimate unavailable: {{ (listing._purchase_estimate?.missing || ['finance settings']).join(', ') }}</div>
      </div>

      <div class="workflow-section">
        <div class="score-title">Contact pipeline</div>
        <div class="detail-rating" @mouseleave="detailHoverRating = 0">
          <button v-for="n in 5" :key="n" :class="['rating-star', 'rating-star-lg', { filled: n <= (detailHoverRating || workflow.rating || 0) }]" type="button" @mouseenter="detailHoverRating = n" @click="workflow.rating = workflow.rating === n ? null : n" :aria-label="`Rate ${n} out of 5 stars`" :aria-pressed="workflow.rating === n" :title="`${n} star${n > 1 ? 's' : ''}`">{{ n <= (detailHoverRating || workflow.rating || 0) ? '★' : '☆' }}</button>
        </div>
        <div class="workflow-grid">
          <label>Status<select v-model="workflow.status"><option>New</option><option>Interested</option><option>Contacted</option><option>Visit planned</option><option>Offer</option><option>On hold</option><option>Rejected</option></select></label>
          <label>Contact date<input v-model="workflow.contact_date" type="date" /></label>
          <label>Follow-up<input v-model="workflow.next_follow_up_date" type="date" /></label>
          <label>Agent<input v-model="workflow.agent_name" type="text" placeholder="Name" /></label>
          <label>Phone<input v-model="workflow.agent_phone" type="tel" /></label>
          <label>Email<input v-model="workflow.agent_email" type="email" /></label>
        </div>
        <button class="btn btn-primary btn-sm" :disabled="workflowSaving" @click="saveWorkflow">{{ workflowSaving ? 'Saving…' : 'Save pipeline' }}</button>
      </div>

      <div class="property-note-section">
        <div class="score-title">Notes <span v-if="noteSaved" class="note-saved-badge">Saved</span></div>
        <textarea class="property-note-input" v-model="note" rows="3" placeholder="Add a note about this property…" @input="scheduleNoteSave"></textarea>
      </div>

      <div class="interaction-section">
        <div class="score-title">Log contact</div>
        <div class="interaction-form">
          <label>Type<select v-model="interactionKind" class="interaction-kind"><option value="call">Call</option><option value="email">Email</option><option value="message">Message</option><option value="visit">Visit</option><option value="other">Other</option></select></label>
          <label>Note<textarea v-model="interactionNote" class="interaction-note" rows="2" placeholder="What happened?" @keyup.ctrl.enter="logInteraction"></textarea></label>
          <label>Next follow-up<input v-model="interactionFollowUp" class="interaction-follow-up" type="date" /></label>
        </div>
        <button class="btn btn-primary btn-sm log-interaction" :disabled="interactionSaving || !interactionNote.trim()" @click="logInteraction">{{ interactionSaving ? 'Saving…' : 'Log interaction' }}</button>
        <div v-if="interactionError" class="interaction-error" aria-live="polite">{{ interactionError }}</div>
        <div v-if="interactions.length" class="interaction-timeline">
          <article v-for="interaction in interactions" :key="interaction.id" class="interaction-item">
            <div class="interaction-meta"><strong>{{ interactionLabel(interaction.kind) }}</strong><span>{{ interactionDate(interaction.occurred_at) }}</span></div>
            <p v-if="interaction.note">{{ interaction.note }}</p>
            <small v-if="interaction.next_follow_up_date">Follow-up: {{ interaction.next_follow_up_date }}</small>
          </article>
        </div>
      </div>

      <div v-if="changes.length" class="changes-section">
        <div class="score-title">Recent changes</div>
        <div v-for="change in changes.slice(-8).reverse()" :key="change.observed_at + change.field" class="change-row">
          <span>{{ change.field === 'price' ? 'Price' : change.field === 'photos' ? 'Photos' : change.field }}</span>
          <strong :class="{ 'change-positive': change.change_type === 'price_reduction' }">{{ change.change_type === 'price_reduction' ? 'Price reduced' : change.change_type === 'photos_added' ? 'Photos added' : `${change.old_value || 'Unknown'} → ${change.new_value || 'Unknown'}` }}</strong>
        </div>
      </div>

    </div>

    <div>

      <table class="detail-table">
        <tr v-for="[k, v] in details" :key="k">
          <td>{{ k }}</td>
          <td>{{ v }}</td>
        </tr>
      </table>

    </div>

    <div v-if="modalOpen" ref="viewer" class="image-modal" role="dialog" aria-modal="true" aria-label="Property photos" @click.self="closeViewer" @keydown.esc.stop="closeViewer">
      <button class="image-modal-close" type="button" aria-label="Close photos" @click="closeViewer">×</button>
      <PhotoCarousel v-model="imageIdx" :images="images" :alt="formatListingAddress(listing) || 'Property'" variant="viewer" />
    </div>
  </div>
</template>
