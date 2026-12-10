import { afterEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import HomeView from '../HomeView.vue'
import { api } from '../../api.js'

const RouterLink = { template: '<a :href="to"><slot /></a>', props: ['to'] }
const off = { enabled: false, interval_days: 1, run_at: '08:00', next_run_at: null, last_run_at: null }
const counts = { active_count: 12, new_count: 3, changed_count: 1, follow_up_count: 2, review_count: 4 }

function today(overrides = {}) {
  return {
    unread_alert_count: 5,
    workspaces: {
      sale: { ...counts, automation: off, last_run: null },
      rent: { ...counts, new_count: 7, automation: off, last_run: null },
    },
    ...overrides,
  }
}

async function mountHome(data: unknown) {
  vi.spyOn(api, 'getToday').mockResolvedValue(data)
  vi.spyOn(api, 'getNotifications').mockResolvedValue({ telegram_chat_id: null })
  const wrapper = mount(HomeView, { global: { stubs: { RouterLink } } })
  await flushPromises()
  return wrapper
}

afterEach(() => vi.restoreAllMocks())

describe('HomeView', () => {
  it('shows a get-started checklist while nothing has been collected, and hides the empty alerts banner', async () => {
    const empty = { ...counts, active_count: 0, new_count: 0 }
    const wrapper = await mountHome(today({
      unread_alert_count: 0,
      workspaces: { sale: { ...empty, automation: off, last_run: null }, rent: { ...empty, automation: off, last_run: null } },
    }))
    expect(wrapper.find('.today-alerts').exists()).toBe(false)
    expect(wrapper.get('.today-quiet').text()).toContain('No unread alerts')
    expect(wrapper.findAll('.today-start li')).toHaveLength(4)
    expect(wrapper.find('.today-start li.done').exists()).toBe(false)
  })

  it('does not show the checklist once listings exist', async () => {
    const wrapper = await mountHome(today())
    expect(wrapper.find('.today-start').exists()).toBe(false)
  })

  it('leads with unread alerts and shows both workspaces', async () => {
    const wrapper = await mountHome(today())
    expect(wrapper.get('.today-alerts-count').text()).toBe('5')
    expect(wrapper.get('a[href="/alerts"]').text()).toBe('Open alerts')
    expect(wrapper.get('.today-panel-sale .today-new-count').text()).toBe('3')
    expect(wrapper.get('.today-panel-rent .today-new-count').text()).toBe('7')
    expect(wrapper.get('.today-panel-sale a[href="/active?triage=follow-up"]').text()).toContain('2')
    expect(wrapper.get('.today-panel-rent a[href="/rent-pipeline"]').text()).toContain('2')
  })

  it('shows each schedule and last result, and offers setup when automation is off', async () => {
    const next = new Date(Date.now() + 3_600_000).toISOString()
    const wrapper = await mountHome(today({
      workspaces: {
        sale: { ...counts, automation: { ...off, enabled: true, interval_days: 2, run_at: '07:30', next_run_at: next },
          last_run: { status: 'ok', finished_at: '2026-12-10T07:00:00Z', new_matches: 1 } },
        rent: { ...counts, automation: off, last_run: { status: 'error', finished_at: '2026-12-10T07:00:00Z', new_matches: null } },
      },
    }))
    const buy = wrapper.get('.today-panel-sale').text()
    expect(buy).toContain('Searches every 2 days at 07:30')
    expect(buy).toContain('Last search found 1 new match')
    expect(wrapper.find('.today-panel-sale a[href="/active?settings=open"]').exists()).toBe(false)
    const rent = wrapper.get('.today-panel-rent').text()
    expect(rent).toContain('Automatic search is off.')
    expect(rent).toContain('The last search failed')
    expect(wrapper.get('.today-panel-rent a[href="/rent?settings=open"]').text()).toBe('Set up')
  })

  it('explains a load failure and retries', async () => {
    const getToday = vi.spyOn(api, 'getToday').mockRejectedValueOnce(new Error('boom')).mockResolvedValue(today())
    const wrapper = mount(HomeView, { global: { stubs: { RouterLink } } })
    await flushPromises()
    expect(wrapper.get('[role=alert]').text()).toContain('Could not load today’s summary.')
    await wrapper.get('[role=alert] button').trigger('click')
    await flushPromises()
    expect(getToday).toHaveBeenCalledTimes(2)
    expect(wrapper.find('.today-alerts-count').exists()).toBe(true)
  })
})
