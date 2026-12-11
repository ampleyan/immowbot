<script setup>
import { computed, ref, watch } from 'vue'
import { formatListingAddress, formatListingDate, isNewToCheck, listingAge, potentialBenefits } from '../views/listingUtils.js'
import { formatScorePoints, scoreBand, scoreCardClass, scoreColor, scoreComponentRows } from '../views/scorePresentation.js'
import { api } from '../api.js'
import { ensureShortlist, listIdsFor, listName, setMembership, SHORTLIST_NAME } from '../savedLists.js'

const props = defineProps(['listing', 'isSaving', 'isChecked', 'showSelect', 'selected'])
const emit = defineEmits(['toggle-select', 'toggle-detail', 'toggle-save', 'quick-status', 'reject', 'updated', 'contact'])

const currentImgIdx = ref(0)
const descriptionExpanded = ref(false)

function contactPhone(listing) {
  return listing._workflow?.agent_phone || listing.agent_phone || ''
}

function contactEmail(listing) {
  return listing._workflow?.agent_email || listing.agent_email || ''
}

function phoneHref(value) {
  return value.trim().replace(/[^\d+*#;]/g, '')
}

function emailHref(value) {
  return encodeURIComponent(value.trim()).replace(/%40/gi, '@')
}

function cardImages(listing) {
  const d = listing.all_property_details || {}
  const seen = new Set()
  return [
    listing.image_url_1, listing.image_url_2,
    d['Image 1 URL'], d['Image 2 URL'], d['Image 3 URL'],
    ...(Array.isArray(listing.images) ? listing.images : []),
  ].filter(u => typeof u === 'string' && u.startsWith('http') && !seen.has(u) && seen.add(u))
}

function stepImg(dir, e) {
  e.stopPropagation()
  const imgs = cardImages(props.listing)
  currentImgIdx.value = (currentImgIdx.value + dir + imgs.length) % imgs.length
}

const noteOpen = ref(false)
const note = ref(props.listing._note || '')
let noteSaveTimer = null

const rejecting = ref(false)
const rejectNote = ref('')

function toggleReject(e) {
  e.stopPropagation()
  rejecting.value = !rejecting.value
  rejectNote.value = ''
  if (rejecting.value) noteOpen.value = false
}

function confirmReject(e) {
  e.stopPropagation()
  emit('reject', rejectNote.value)
  rejecting.value = false
  rejectNote.value = ''
}

const rating = ref(props.listing._workflow?.rating || 0)
const hoverRating = ref(0)
const ratingSaving = ref(false)
const ratingJustSaved = ref(false)
const saveError = ref('')

async function setRating(n) {
  const previous = rating.value
  rating.value = rating.value === n ? 0 : n
  ratingSaving.value = true
  saveError.value = ''
  try {
    await api.saveWorkflow(props.listing.source, props.listing.source_listing_id, { ...(props.listing._workflow || {}), rating: rating.value || null })
    ratingJustSaved.value = true
    setTimeout(() => { ratingJustSaved.value = false }, 900)
    emit('updated')
  } catch {
    rating.value = previous
    saveError.value = "Couldn't save the rating. Try again."
  }
  ratingSaving.value = false
}

// Saving: one tap adds to the Shortlist; list membership shows as removable chips.
const listIds = computed({
  get: () => listIdsFor(props.listing),
  set: ids => setMembership(props.listing, ids),
})
// A fresh server copy replaces any local guess.
watch(() => props.listing._list_ids, ids => setMembership(props.listing, ids || []))
const isSaved = computed(() => listIds.value.length > 0)
const saveMessage = ref('')
let saveMessageTimer = null
function flashSaveMessage(text) {
  saveMessage.value = text
  clearTimeout(saveMessageTimer)
  saveMessageTimer = setTimeout(() => { saveMessage.value = '' }, 4000)
}
async function quickSave() {
  const key = [props.listing.source, String(props.listing.source_listing_id)]
  saveError.value = ''
  try {
    const shortlist = await ensureShortlist()
    if (!isSaved.value) {
      listIds.value = [...listIds.value, shortlist.id]
      await api.addToList(shortlist.id, ...key)
      flashSaveMessage(`Saved to ${SHORTLIST_NAME}`)
    } else if (listIds.value.length === 1 && listIds.value[0] === shortlist.id) {
      listIds.value = []
      await api.removeFromList(shortlist.id, ...key)
      flashSaveMessage(`Removed from ${SHORTLIST_NAME}`)
    } else {
      emit('toggle-save')
      return
    }
    emit('updated')
  } catch {
    listIds.value = [...(props.listing._list_ids || [])]
    saveError.value = "Couldn't update your lists. Try again."
  }
}
async function removeFromSavedList(id) {
  const previous = listIds.value
  listIds.value = listIds.value.filter(listId => listId !== id)
  try {
    await api.removeFromList(id, props.listing.source, String(props.listing.source_listing_id))
    emit('updated')
  } catch {
    listIds.value = previous
    saveError.value = "Couldn't update your lists. Try again."
  }
}

const pendingAction = ref(null)
function triggerActionFeedback(action, cb) {
  pendingAction.value = action
  cb()
  setTimeout(() => { pendingAction.value = null }, 350)
}

function toggleNote(e) {
  e.stopPropagation()
  noteOpen.value = !noteOpen.value
}

function scheduleNoteSave() {
  clearTimeout(noteSaveTimer)
  noteSaveTimer = setTimeout(async () => {
    try {
      saveError.value = ''
      await api.saveNote(props.listing.source, props.listing.source_listing_id, note.value)
      emit('updated')
    } catch {
      saveError.value = "Couldn't save the note. Try again."
    }
  }, 800)
}

function fmtPrice(p) {
  if (!p) return '—'
  return '€' + Math.round(p).toLocaleString('nl-BE')
}

function epcClass(score) {
  return ['A++', 'A+', 'A', 'B'].includes(score) ? 'epc-green' : score === 'C' ? 'epc-yellow' : 'epc-red'
}

function getImage(listing) {
  const d = listing.all_property_details || {}
  const candidates = [
    listing.image_url_1, listing.image_url_2,
    d['Image 1 URL'], d['Image 2 URL'],
    ...(Array.isArray(listing.images) ? listing.images : []),
  ]
  return candidates.find(u => typeof u === 'string' && u.startsWith('http')) || null
}

function scoreClass(score) {
  return `pill ${scoreCardClass(score)}`
}

function scoreLabel(score) {
  if (score === null || score === undefined) return '—'
  return Math.round(score)
}

function scoreHighlights(listing) {
  if (listing._score === null || listing._score === undefined || !listing._components) return []
  return scoreComponentRows(listing)
    .filter(component => component.points !== 0)
    .sort((a, b) => Math.abs(b.points) - Math.abs(a.points))
    .slice(0, 3)
    .map(component => ({ ...component, value: formatScorePoints(component.points) }))
}

// Why this score: the three biggest positive and two biggest negative contributors.
function scoreBreakdown(listing) {
  if (listing._score === null || listing._score === undefined || !listing._components) return { up: [], down: [] }
  const rows = scoreComponentRows(listing).filter(c => c.points !== 0).map(c => ({ ...c, value: formatScorePoints(c.points) }))
  return {
    up: rows.filter(c => c.points > 0).sort((a, b) => b.points - a.points).slice(0, 3),
    down: rows.filter(c => c.points < 0).sort((a, b) => a.points - b.points).slice(0, 2),
  }
}

const scoreOpen = ref(false)
const metaOpen = ref(false)
function toggleScore(event) {
  event.stopPropagation()
  scoreOpen.value = !scoreOpen.value
}

function ringStyle(score) {
  const pct = Math.max(0, Math.min(100, Math.round(Number(score) || 0)))
  return { '--ring-pct': `${pct}%`, '--ring-color': scoreColor(score) }
}

function descriptionSnippet(listing) {
  const raw = listing.description_english || listing.description || ''
  const readable = String(raw)
    .replace(/<br\s*\/?>/gi, ' ')
    .replace(/<[^>]*>/g, ' ')
    .replace(/\s+/g, ' ')
    .trim()
  return readable
}

function specs(l) {
  const parts = []
  if (l.bedrooms) parts.push(`${Math.round(l.bedrooms)} bd`)
  if (l.surface_area) parts.push(`${Math.round(l.surface_area)} m²`)
  const floor = (l.all_property_details || {})['Floor']
  if (floor != null) parts.push(`floor ${floor}`)
  return parts.join(' · ') || '—'
}

function outdoorFeatures(l) {
  const features = []
  if (l.outdoor_terrace || l.outdoor_surface) features.push(l.outdoor_surface ? `Terrace ${Math.round(l.outdoor_surface)} m²` : 'Terrace')
  if (l.outdoor_garden) features.push('Garden')
  return features
}

function fmtUpdatedAt(iso) {
  if (!iso) return null
  const d = new Date(iso)
  const diffMs = Date.now() - d.getTime()
  const diffH = diffMs / 3600000
  if (diffH < 1) return 'updated just now'
  if (diffH < 24) return `updated ${Math.floor(diffH)}h ago`
  const diffD = Math.floor(diffH / 24)
  if (diffD === 1) return 'updated yesterday'
  if (diffD < 7) return `updated ${diffD}d ago`
  return `updated ${d.toLocaleDateString('en-BE', { day: 'numeric', month: 'short' })}`
}

function hasParking(l) {
  const d = l.all_property_details || {}
  return !!(d['Garage'] || d['Parking indoor'] || d['Parking outdoor'] || d['Parking closed box'] || l.garage || l.parking)
}

function followUpAlert(l) {
  const date = l._workflow?.next_follow_up_date
  if (!date) return null
  const today = new Date().toISOString().slice(0, 10)
  if (date < today) return { label: `Follow-up overdue · ${date}`, overdue: true }
  if (date === today) return { label: 'Follow-up today', overdue: false }
  return null
}
</script>

<template>
  <div
    :class="['card', { checked: isChecked, excluded: listing._exclusions?.length > 0, selected, 'no-select': showSelect === false, 'new-to-check': isNewToCheck(listing) }]"
    @click="emit('toggle-detail')"
  >
    <div class="card-inner">
      <div v-if="showSelect !== false" class="card-checkbox">
        <input type="checkbox" :checked="isChecked" :aria-label="`Select ${formatListingAddress(listing)}`" @click.stop @keydown.stop @change="emit('toggle-select')" />
      </div>

      <div class="card-img" @click.stop @keydown.stop>
        <template v-if="cardImages(listing).length">
          <img :src="cardImages(listing)[currentImgIdx]" :alt="listing.source" loading="lazy" />
          <template v-if="cardImages(listing).length > 1">
            <button class="card-carousel-btn card-carousel-prev" type="button" aria-label="Previous property photo" @click="stepImg(-1, $event)">‹</button>
            <button class="card-carousel-btn card-carousel-next" type="button" aria-label="Next property photo" @click="stepImg(1, $event)">›</button>
            <div class="card-carousel-dots">
              <i v-for="(_, i) in cardImages(listing)" :key="i" :class="['card-carousel-dot', { active: i === currentImgIdx }]"></i>
            </div>
          </template>
        </template>
        <div v-else class="card-img-placeholder">🏠</div>
        <button
          type="button"
          class="card-score-overlay"
          :style="ringStyle(listing._score)"
          :aria-expanded="scoreOpen"
          :aria-label="listing._score == null ? 'Score unavailable' : `Score ${scoreLabel(listing._score)} out of 100, ${scoreBand(listing._score)?.label}. Show why`"
          @click="toggleScore"
          @keydown.stop
        >
          <span class="card-score-number">{{ scoreLabel(listing._score) }}</span>
        </button>
        <span v-if="scoreBand(listing._score)" :class="['card-score-band', scoreCardClass(listing._score)]">{{ scoreBand(listing._score).shortLabel }}</span>
        <slot name="expanded-map" />
      </div>

      <div class="card-data">
        <div class="card-price-row">
          <span class="card-price">{{ fmtPrice(listing.price) }}{{ listing.transaction_type === 'rent' && listing.price ? ' / month' : '' }}</span>
          <span class="card-type">{{ (listing.property_type || '').replace(/^\w/, c => c.toUpperCase()) }}</span>
        </div>
        <div class="card-specs">{{ specs(listing) }}</div>
        <button class="card-address card-open-detail" type="button" :data-listing-url="listing.url" :aria-label="`View details for ${formatListingAddress(listing)}`" @click.stop="emit('toggle-detail')">{{ formatListingAddress(listing) }}</button>
        <div :class="['card-id', { 'meta-open': metaOpen }]" :title="[listing.source_listing_id && `ID ${listing.source_listing_id}`, formatListingDate(listing.source_created_at) && `Ad ${formatListingDate(listing.source_created_at)}`, formatListingDate(listing._first_seen_at) && `Scraped ${formatListingDate(listing._first_seen_at)}`].filter(Boolean).join(' · ')">
          <span v-if="listing.source_listing_id" class="card-meta-extra">ID: {{ listing.source_listing_id }}</span>
          <span v-if="formatListingDate(listing.source_created_at)" class="card-scraped-at card-meta-extra">Ad {{ formatListingDate(listing.source_created_at) }}</span>
          <span v-if="formatListingDate(listing._first_seen_at)" class="card-scraped-at card-meta-extra">Scraped {{ formatListingDate(listing._first_seen_at) }}</span>
          <span v-if="listingAge(listing)" class="card-scraped-at">{{ listingAge(listing).label }} {{ listingAge(listing).days }} {{ listingAge(listing).days === 1 ? 'day' : 'days' }}</span>
          <span v-if="fmtUpdatedAt(listing._last_updated_at)" class="card-scraped-at">{{ fmtUpdatedAt(listing._last_updated_at) }}</span>
        </div>
        <button class="card-details-toggle" type="button" :aria-expanded="metaOpen" :aria-label="`${metaOpen ? 'Hide' : 'Show'} listing ID and scrape dates for ${formatListingAddress(listing)}`" @click.stop="metaOpen = !metaOpen">Details <span aria-hidden="true">{{ metaOpen ? '⌃' : '⌄' }}</span></button>
        <div v-if="scoreOpen && (scoreBreakdown(listing).up.length || scoreBreakdown(listing).down.length)" class="card-score-summary" aria-label="Why this score" @click.stop>
          <strong class="score-why-title">Why {{ scoreLabel(listing._score) }}</strong>
          <span v-for="component in scoreBreakdown(listing).up" :key="component.key" class="score-highlight-positive">{{ component.label }} {{ component.value }}</span>
          <span v-for="component in scoreBreakdown(listing).down" :key="component.key" class="score-highlight-negative">{{ component.label }} {{ component.value }}</span>
        </div>
        <div v-if="followUpAlert(listing)" :class="['card-followup-alert', { overdue: followUpAlert(listing).overdue }]">
          {{ followUpAlert(listing).overdue ? '⚠' : '🔔' }} {{ followUpAlert(listing).label }}
        </div>
        <div v-if="listing._smart_list_reason" class="card-smart-reason">{{ listing._smart_list_reason }}</div>
        <div class="card-badges">
          <span v-if="listing.epc_score" :class="['pill-epc', epcClass(listing.epc_score)]">
            EPC {{ listing.epc_score }}
          </span>
          <span class="pill pill-neutral">{{ listing.source }}</span>
          <span v-if="listing._availability_status === 'gone'" class="pill pill-red">GONE</span>
          <span v-if="isNewToCheck(listing)" class="pill pill-new">NEW TO CHECK</span>
          <span v-if="listing._exclusions?.length" class="pill pill-red">excluded</span>
          <span v-if="listing.under_option" class="pill pill-under-option">UNDER OPTION</span>
          <span v-if="listing._price_reduced" class="pill pill-green">↓ price reduced</span>
          <span v-if="listing.has_tenant" class="pill pill-yellow">tenant in place</span>
          <span v-if="listing.monthly_charges" class="pill pill-neutral">€{{ Math.round(listing.monthly_charges) }}/mo charges</span>
          <span v-if="hasParking(listing)" class="pill pill-neutral">🅿 parking</span>
          <span v-for="benefit in potentialBenefits(listing)" :key="benefit" class="pill pill-benefit">✦ {{ benefit }}</span>
          <span v-for="feature in outdoorFeatures(listing)" :key="feature" class="pill pill-outdoor">🌿 {{ feature }}</span>
          <span v-for="id in listIds" :key="'list-' + id" class="pill pill-list" @click.stop>{{ listName(id) }}<button type="button" class="pill-list-remove" :aria-label="`Remove from ${listName(id)}`" @click.stop="removeFromSavedList(id)">×</button></span>
          <span v-if="listing._note" class="pill pill-green">note</span>
        </div>
      </div>

      <div v-if="descriptionSnippet(listing)" :class="['card-desc', { expanded: descriptionExpanded }]">
        <p>{{ descriptionSnippet(listing) }}</p>
        <button
          v-if="descriptionSnippet(listing).length > 180"
          class="card-description-toggle"
          type="button"
          :aria-expanded="descriptionExpanded"
          @click.stop="descriptionExpanded = !descriptionExpanded"
        >{{ descriptionExpanded ? 'Show less' : 'Read description' }}</button>
      </div>

      <div class="card-actions">
        <a v-if="contactPhone(listing)" class="card-action-btn btn-ghost" :href="`tel:${phoneHref(contactPhone(listing))}`" :aria-label="`Call ${contactPhone(listing)}`" :title="`Call ${contactPhone(listing)}`" @click.stop>
          <svg class="card-action-icon" viewBox="0 0 24 24" aria-hidden="true"><path d="M7 3.75h2.1a1.5 1.5 0 0 1 1.45 1.12l.7 2.65a1.5 1.5 0 0 1-.52 1.57L9.2 10.3a14.2 14.2 0 0 0 4.5 4.5l1.22-1.54a1.5 1.5 0 0 1 1.57-.52l2.65.7a1.5 1.5 0 0 1 1.12 1.45V17a2.25 2.25 0 0 1-2.45 2.24A16.8 16.8 0 0 1 4.76 8.45 2.25 2.25 0 0 1 7 6z"/></svg>
        </a>
        <a v-if="contactEmail(listing)" class="card-action-btn btn-ghost" :href="`mailto:${emailHref(contactEmail(listing))}`" :aria-label="`Email ${contactEmail(listing)}`" :title="`Email ${contactEmail(listing)}`" @click.stop>
          <svg class="card-action-icon" viewBox="0 0 24 24" aria-hidden="true"><rect x="3.5" y="5.5" width="17" height="13" rx="2"/><path d="m4.5 7 7.5 6 7.5-6"/></svg>
        </a>
        <button v-if="!contactPhone(listing) && !contactEmail(listing)" class="card-action-btn btn-ghost" type="button" title="Add contact details" aria-label="Add contact details" @click.stop="emit('contact')">
          <svg class="card-action-icon" viewBox="0 0 24 24" aria-hidden="true"><circle cx="9" cy="8" r="3.25"/><path d="M3.5 19a5.5 5.5 0 0 1 11 0M18 8v6m-3-3h6"/></svg>
        </button>
        <button v-if="listing.transaction_type !== 'rent'" :class="['card-action-btn', isSaved ? 'btn-saved' : 'btn-ghost', { 'action-pending': pendingAction === 'save' }]" type="button" :aria-pressed="isSaved" :aria-label="isSaved ? 'Saved. Remove from Shortlist or manage lists' : 'Save to Shortlist'" :title="isSaved ? 'Saved' : 'Save to Shortlist'" @click.stop="triggerActionFeedback('save', quickSave)">
          <svg class="card-action-icon" viewBox="0 0 24 24" aria-hidden="true" :fill="isSaved ? 'currentColor' : 'none'"><path d="M6.5 4.25h11A1.75 1.75 0 0 1 19.25 6v14.5L12 16.25l-7.25 4.25V6A1.75 1.75 0 0 1 6.5 4.25Z"/></svg>
        </button>
        <span v-if="saveMessage" class="card-save-message" role="status" @click.stop>{{ saveMessage }} · <button type="button" class="card-save-manage" @click.stop="emit('toggle-save')">{{ isSaving ? 'Close' : 'Add to list' }}</button></span>
        <button :class="['card-action-btn', listing._workflow?.status === 'Interested' ? 'btn-interested' : 'btn-ghost', { 'action-pending': pendingAction === 'interested' }]" type="button" aria-label="Mark as interested" :aria-pressed="listing._workflow?.status === 'Interested'" title="Interested" @click.stop="triggerActionFeedback('interested', () => emit('quick-status', 'Interested'))">♥</button>
        <button :class="['card-action-btn', note ? 'btn-yellow' : 'btn-ghost']" type="button" :aria-label="noteOpen ? 'Close property note' : 'Add property note'" :title="noteOpen ? 'Close note' : 'Add note'" @click.stop="toggleNote">
          <svg width="13" height="13" viewBox="0 0 16 16" fill="currentColor"><path d="M2 2h12v9H9l-3 3v-3H2V2zm1 1v7h3v2l2-2h5V3H3z"/></svg>
        </button>
        <button :class="['card-action-btn', listing._workflow?.status === 'Rejected' || rejecting ? 'btn-red' : 'btn-ghost', { 'action-pending': pendingAction === 'reject' }]" type="button" aria-label="Reject property" :aria-pressed="listing._workflow?.status === 'Rejected' || rejecting" title="Reject property" @click.stop="(e) => { triggerActionFeedback('reject', () => {}); toggleReject(e) }">
          <svg class="card-action-icon" viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="8.5"/><path d="M8.5 12h7"/></svg>
        </button>
        <div :class="['card-rating', { 'is-saving': ratingSaving }]" role="group" aria-label="Rate this property" @click.stop @mouseleave="hoverRating = 0">
          <button v-for="n in 5" :key="n" :class="['rating-star', { filled: n <= (hoverRating || rating) }]" type="button" @mouseenter="hoverRating = n" @click.stop="setRating(n)" :aria-label="`Rate ${n} out of 5 stars`" :aria-pressed="rating === n" :title="`${n} star${n > 1 ? 's' : ''}`">{{ n <= (hoverRating || rating) ? '★' : '☆' }}</button>
          <span v-if="ratingJustSaved" class="card-rating-saved-badge">✓</span>
          <span v-if="saveError" class="card-save-error" role="alert">{{ saveError }}</span>
        </div>
      </div>
    </div>
    <div v-if="noteOpen" class="card-note-wrap" @click.stop @keydown.stop>
      <label class="visually-hidden" :for="`property-note-${listing.source_listing_id}`">Note for {{ formatListingAddress(listing) }}</label>
      <textarea :id="`property-note-${listing.source_listing_id}`" class="card-note-input" v-model="note" rows="2" placeholder="Add a note…" @input="scheduleNoteSave" autofocus></textarea>
    </div>
    <div v-if="rejecting" class="card-note-wrap" @click.stop @keydown.stop>
      <label class="visually-hidden" :for="`property-rejection-${listing.source_listing_id}`">Reason for rejecting {{ formatListingAddress(listing) }}</label>
      <textarea :id="`property-rejection-${listing.source_listing_id}`" class="card-note-input" v-model="rejectNote" rows="2" placeholder="Reason for rejection (optional)…" autofocus></textarea>
      <div class="card-reject-confirm">
        <button class="btn btn-ghost btn-sm" @click.stop="rejecting = false">Cancel</button>
        <button class="btn btn-sm card-reject-btn" @click="confirmReject">Confirm rejection</button>
      </div>
    </div>
  </div>
</template>
