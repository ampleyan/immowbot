import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import PropertyCard from '../PropertyCard.vue'

const listing = {
  url: 'https://example.test/listing/1',
  price: 325000,
  property_type: 'apartment',
  bedrooms: 2,
  surface_area: 92,
  postcode: '2018',
  source: 'immoweb',
  source_listing_id: '1',
  epc_score: 'B',
  _score: 78,
  _components: {
    price: 28,
    surface_area: 21,
    bedrooms: 12,
    epc: 14,
    completeness: 3,
  },
  description_english: '<p>Bright home</p><br><strong>Near the park</strong>',
  source_created_at: '2025-01-23T10:00:00Z',
  _first_seen_at: '2026-09-18T08:00:00Z',
}

describe('PropertyCard', () => {
  it('renders descriptions as readable text without portal markup', () => {
    const wrapper = mount(PropertyCard, { props: { listing } })

    expect(wrapper.find('.card-desc').text()).toContain('Bright home Near the park')
    expect(wrapper.find('.card-desc').text()).not.toContain('<p>')
    expect(wrapper.find('.card-desc').text()).not.toContain('<strong>')
  })

  it('shows the score ring and band, and explains the score on demand', async () => {
    const wrapper = mount(PropertyCard, { props: { listing } })

    expect(wrapper.find('.card-score-band').exists()).toBe(true)
    expect(wrapper.find('.card-score-summary').exists()).toBe(false)

    await wrapper.get('.card-score-overlay').trigger('click')
    const summary = wrapper.get('.card-score-summary').text()
    expect(summary).toContain('Price +28 pts')
    expect(summary).toContain('Surface area +21 pts')

    await wrapper.get('.card-score-overlay').trigger('click')
    expect(wrapper.find('.card-score-summary').exists()).toBe(false)
  })

  it('grades EPC chips by energy rating', () => {
    const wrapper = mount(PropertyCard, { props: { listing: { ...listing, epc_score: 'C' } } })
    expect(wrapper.find('.pill-epc').classes()).toContain('epc-yellow')
  })

  it('shows the source listing id in the overview', () => {
    const wrapper = mount(PropertyCard, { props: { listing } })
    expect(wrapper.find('.card-id').text()).toContain('ID: 1')
  })

  it('shows source and tool dates in day-month-year format', () => {
    const wrapper = mount(PropertyCard, { props: { listing } })
    expect(wrapper.find('.card-id').text()).toContain('Ad 23.01.2025')
    expect(wrapper.find('.card-id').text()).toContain('Scraped 18.09.2026')
  })

  it('shows outdoor features in the overview', () => {
    const wrapper = mount(PropertyCard, {
      props: { listing: { ...listing, outdoor_terrace: true, outdoor_surface: 18, outdoor_garden: true } },
    })

    expect(wrapper.findAll('.pill-outdoor').map(pill => pill.text())).toEqual(['🌿 Terrace 18 m²', '🌿 Garden'])
  })

  it('marks a fresh unreviewed listing as new to check', () => {
    const wrapper = mount(PropertyCard, {
      props: { listing: { ...listing, _first_seen_at: new Date().toISOString() } },
    })

    expect(wrapper.find('.pill-new').text()).toBe('NEW TO CHECK')
    expect(wrapper.find('.card').classes()).toContain('new-to-check')
  })

  it('removes the new-to-check marker after a note or workflow status', () => {
    const withNote = mount(PropertyCard, { props: { listing: { ...listing, _first_seen_at: new Date().toISOString(), _note: 'reviewed' } } })
    const withStatus = mount(PropertyCard, { props: { listing: { ...listing, _first_seen_at: new Date().toISOString(), _workflow: { status: 'Interested' } } } })

    expect(withNote.find('.pill-new').exists()).toBe(false)
    expect(withNote.find('.card').classes()).not.toContain('new-to-check')
    expect(withStatus.find('.pill-new').exists()).toBe(false)
  })

  it('makes an under-option listing unmistakable while keeping it visible', () => {
    const wrapper = mount(PropertyCard, { props: { listing: { ...listing, under_option: true } } })

    expect(wrapper.find('.pill-under-option').text()).toBe('UNDER OPTION')
  })

  it('marks excluded listings with a dimmed card state', () => {
    const wrapper = mount(PropertyCard, {
      props: { listing: { ...listing, _exclusions: ['below target price'] } },
    })

    expect(wrapper.find('.card').classes()).toContain('excluded')
  })

  it('opens details from the row while keeping controls independent', async () => {
    const wrapper = mount(PropertyCard, { props: { listing } })

    await wrapper.find('.card').trigger('click')
    expect(wrapper.emitted('toggle-detail')).toHaveLength(1)

    await wrapper.get('button[title="Add to list"]').trigger('click')
    expect(wrapper.emitted('toggle-save')).toHaveLength(1)
    expect(wrapper.emitted('toggle-detail')).toHaveLength(1)

    await wrapper.find('input[type="checkbox"]').trigger('click')
    expect(wrapper.emitted('toggle-detail')).toHaveLength(1)
    await wrapper.find('input[type="checkbox"]').trigger('change')
    expect(wrapper.emitted('toggle-select')).toHaveLength(1)
    expect(wrapper.emitted('toggle-detail')).toHaveLength(1)
  })

  it('offers reversible shortlist and reject actions', async () => {
    const wrapper = mount(PropertyCard, { props: { listing } })

    await wrapper.get('button[title="Interested"]').trigger('click')
    await wrapper.get('button[title="Reject"]').trigger('click')
    await wrapper.get('button.card-reject-btn').trigger('click')

    expect(wrapper.emitted('quick-status')?.map(event => event[0])).toEqual(['Interested'])
    expect(wrapper.emitted('reject')?.map(event => event[0])).toEqual([''])
  })
})
