<script setup>
import { ref, computed, watch } from 'vue'
import { api } from '../api.js'
import { listIdsFor, refreshSavedLists, setMembership } from '../savedLists.js'

const props = defineProps(['listing', 'allLists'])
const emit = defineEmits(['updated'])

const inListIds = computed(() => new Set(listIdsFor(props.listing)))
function setInList(ids) { setMembership(props.listing, [...ids]) }
const note = ref(props.listing._note || '')
const newListName = ref('')

watch(() => props.listing, (l) => {
  note.value = l._note || ''
  newListName.value = ''
})

const src = computed(() => props.listing.source || '')
const lid = computed(() => String(props.listing.source_listing_id || ''))

const error = ref('')
async function toggleList(list, checked) {
  error.value = ''
  try {
    if (checked) await api.addToList(list.id, src.value, lid.value)
    else await api.removeFromList(list.id, src.value, lid.value)
    const next = new Set(inListIds.value)
    checked ? next.add(list.id) : next.delete(list.id)
    setInList(next)
    emit('updated')
  } catch {
    error.value = "Couldn't update your lists. Try again."
  }
}

async function createAndAdd() {
  const name = newListName.value.trim()
  if (!name) return
  error.value = ''
  try {
    const created = await api.createList(name)
    await api.addToList(created.id, src.value, lid.value)
    setInList([...inListIds.value, created.id])
    newListName.value = ''
    await refreshSavedLists()
    emit('updated')
  } catch {
    error.value = "Couldn't create the list. Try again."
  }
}

async function saveNote() {
  await api.saveNote(src.value, lid.value, note.value)
  emit('updated')
}
</script>

<template>
  <div class="save-panel" @click.stop>
    <fieldset class="save-panel-lists">
      <legend>Lists</legend>
      <label v-for="lst in allLists || []" :key="lst.id" class="save-panel-option">
        <input type="checkbox" :checked="inListIds.has(lst.id)" @change="toggleList(lst, $event.target.checked)" />
        <span>{{ lst.name }}</span>
        <small>{{ lst.item_count ?? '' }}</small>
      </label>
      <p v-if="!(allLists || []).length" class="save-panel-empty">No lists yet. Create one below.</p>
    </fieldset>
    <form class="save-panel-row" @submit.prevent="createAndAdd">
      <label class="visually-hidden" :for="`new-list-${lid}`">New list name</label>
      <input :id="`new-list-${lid}`" v-model="newListName" type="text" placeholder="New list, e.g. Near school" />
      <button class="btn btn-secondary btn-sm" type="submit" :disabled="!newListName.trim()">Create and add</button>
    </form>
    <p v-if="error" class="card-save-error" role="alert">{{ error }}</p>
    <hr class="save-panel-divider" />
    <label class="save-panel-note-label" :for="`save-note-${lid}`">Note</label>
    <textarea :id="`save-note-${lid}`" v-model="note" rows="3" placeholder="Notes about this property…"></textarea>
    <button class="btn btn-primary btn-sm" @click="saveNote">Save note</button>
  </div>
</template>
