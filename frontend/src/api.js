const BASE = '/api'
let alertsRequest = null
let briefSummaryRequest = null
let alertSummaryRequest = null

const rentalQuery = rental => rental ? '?transaction=rent' : ''

async function req(method, path, body) {
  const opts = { method, headers: {} }
  if (body !== undefined) {
    opts.headers['Content-Type'] = 'application/json'
    opts.body = JSON.stringify(body)
  }
  const r = await fetch(BASE + path, opts)
  const text = await r.text()
  if (!r.ok) throw new Error(text || `Request failed (${r.status})`)
  if (!text.trim()) throw new Error(`Empty response from ${method} ${path}`)
  try {
    return JSON.parse(text)
  } catch {
    throw new Error(`Invalid JSON from ${method} ${path}`)
  }
}

export const api = {
  health: () => req('GET', '/health'),
  login: (username, password) => req('POST', '/auth/login', { username, password }),
  checkInvite: (token) => req('GET', `/register/${token}`),
  register: (token, username, password) => req('POST', `/register/${token}`, { username, password }),
  checkTrusted: () => req('GET', '/auth/trusted'),
  loginTrusted: () => req('POST', '/auth/login-trusted'),
  me: () => req('GET', '/auth/me'),
  logout: () => req('POST', '/auth/logout'),
  getBriefSummary: () => {
    if (!briefSummaryRequest) {
      briefSummaryRequest = req('GET', '/brief').finally(() => { briefSummaryRequest = null })
    }
    return briefSummaryRequest
  },
  getAlertSummary: () => {
    if (!alertSummaryRequest) {
      alertSummaryRequest = req('GET', '/alerts/summary').finally(() => { alertSummaryRequest = null })
    }
    return alertSummaryRequest
  },
  listings: rental => req('GET', '/listings' + rentalQuery(rental)),
  getConfig: rental => req('GET', '/config' + rentalQuery(rental)),
  getToday: () => req('GET', '/today'),
  getAutomation: rental => req('GET', '/automation' + rentalQuery(rental)),
  saveAutomation: (data, rental) => req('PUT', '/automation' + rentalQuery(rental), data),
  getNotifications: () => req('GET', '/notifications'),
  saveNotifications: telegram_chat_id => req('PUT', '/notifications', { telegram_chat_id }),
  testNotifications: () => req('POST', '/notifications/test'),
  updateConfig: (data, rental) => req('PUT', '/config' + rentalQuery(rental), data),
  listUsers: () => req('GET', '/users'),
  createUser: (username, password) => req('POST', '/users', { username, password }),
  getSettings: () => req('GET', '/settings'),
  updateSettings: (data) => req('PUT', '/settings', data),
  testOllama: (data) => req('POST', '/settings/test-ollama', data),
  testDatabase: (data) => req('POST', '/settings/test-database', data),
  getRentProgress: () => req('GET', '/runs/progress?transaction=rent'),
  getRuns: rental => req('GET', '/runs' + rentalQuery(rental)),
  getRunListings: (id) => req('GET', `/runs/${id}/listings`),
  startRun: rental => req('POST', '/runs' + rentalQuery(rental)),
  startSelectedRun: (listings, rental) => req('POST', '/runs/selected' + rentalQuery(rental), { listings }),
  cancelRun: (rental = false) => req('DELETE', `/runs/active?transaction=${rental ? 'rent' : 'sale'}`),
  getLists: () => req('GET', '/lists'),
  createList: (name) => req('POST', '/lists', { name }),
  deleteList: (id) => req('DELETE', `/lists/${id}`),
  getListItems: (id) => req('GET', `/lists/${id}/items`),
  addToList: (listId, source, sid) => req('POST', `/lists/${listId}/items`, { source, source_listing_id: sid }),
  removeFromList: (listId, source, sid) => req('DELETE', `/lists/${listId}/items/${source}/${sid}`),
  getNote: (source, sid) => req('GET', `/notes/${source}/${sid}`),
  saveNote: (source, sid, note) => req('PUT', `/notes/${source}/${sid}`, { note }),
  deleteListing: (source, sid) => req('DELETE', `/listings/${source}/${sid}`),
  getSmartLists: () => req('GET', '/smart-lists'),
  createSmartList: (name, rule) => req('POST', '/smart-lists', { name, rule }),
  updateSmartList: (id, data) => req('PATCH', `/smart-lists/${id}`, data),
  deleteSmartList: (id) => req('DELETE', `/smart-lists/${id}`),
  getSmartListItems: (id) => req('GET', `/smart-lists/${id}/items`),
  getListingChanges: (source, sid) => req('GET', `/changes/${source}/${sid}`),
  getWorkflow: (source, sid) => req('GET', `/workflow/${source}/${sid}`),
  saveWorkflow: (source, sid, data) => req('PUT', `/workflow/${source}/${sid}`, data),
  getInteractions: (source, sid) => req('GET', `/interactions/${source}/${sid}`),
  addInteraction: (source, sid, data) => req('POST', `/interactions/${source}/${sid}`, data),
  getDuplicates: () => req('GET', '/duplicates'),
  mergeDuplicates: (keep, remove) => req('POST', '/duplicates/merge', { keep, remove }),
  getListingsBatch: (ids) => req('POST', '/listings/batch', { ids }),
  translateSelected: (listings) => req('POST', '/translate/selected', { listings }),
  translateStale: () => req('POST', '/translate/stale'),
  listStale: () => req('GET', '/translate/stale'),
  getAlerts: () => {
    if (!alertsRequest) {
      alertsRequest = req('GET', '/alerts').finally(() => { alertsRequest = null })
    }
    return alertsRequest
  },
  markAlertRead: (id) => req('POST', `/alerts/${id}/read`),
  clearAlerts: () => req('DELETE', '/alerts'),
  changePassword: (current_password, new_password) => req('PUT', '/users/me/password', { current_password, new_password }),
}
