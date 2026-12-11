// Shared view of the user's custom lists, so cards can show list names and save in one tap.
import { ref } from 'vue'
import { api } from './api.js'

export const SHORTLIST_NAME = 'Shortlist'
export const savedLists = ref([])

export function setSavedLists(lists) {
  savedLists.value = Array.isArray(lists) ? lists : []
}

export async function refreshSavedLists() {
  try { setSavedLists(await api.getLists()) } catch {}
  return savedLists.value
}

export function listName(id) {
  return savedLists.value.find(list => list.id === id)?.name || 'List'
}

// The default list a one-tap save goes to; created on first use.
export async function ensureShortlist() {
  const lists = savedLists.value.length ? savedLists.value : await refreshSavedLists()
  const existing = lists.find(list => list.name.toLowerCase() === SHORTLIST_NAME.toLowerCase())
  if (existing) return existing
  const created = await api.createList(SHORTLIST_NAME)
  setSavedLists([...savedLists.value, { ...created, item_count: 0 }])
  return created
}

// Latest known list membership per listing, so the card and the list picker agree
// before the listings reload catches up.
export const membership = ref({})
export function membershipKey(listing) {
  return `${listing?.source || ''}:${listing?.source_listing_id ?? ''}`
}
export function setMembership(listing, ids) {
  membership.value = { ...membership.value, [membershipKey(listing)]: [...ids] }
}
export function listIdsFor(listing) {
  return membership.value[membershipKey(listing)] ?? listing?._list_ids ?? []
}
