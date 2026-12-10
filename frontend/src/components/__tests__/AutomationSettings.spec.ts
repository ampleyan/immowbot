import { afterEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import AutomationSettings from '../AutomationSettings.vue'
import { api } from '../../api.js'

const RouterLink = { template: '<a :href="to"><slot /></a>', props: ['to'] }

function mockApi(overrides = {}, chatId = '') {
  vi.spyOn(api, 'getAutomation').mockResolvedValue({ enabled: false, interval_days: 1, run_at: '08:00', last_run_at: null, next_run_at: null, ...overrides })
  vi.spyOn(api, 'getNotifications').mockResolvedValue({ telegram_available: true, telegram_chat_id: chatId })
  return vi.spyOn(api, 'saveAutomation').mockResolvedValue({})
}

afterEach(() => vi.restoreAllMocks())

describe('AutomationSettings', () => {
  it('saves the chosen schedule for its workspace when the dialog asks it to', async () => {
    const save = mockApi()
    const wrapper = mount(AutomationSettings, { props: { rental: true }, global: { stubs: { RouterLink } } })
    await flushPromises()
    await wrapper.get('input[type=checkbox]').setValue(true)
    await wrapper.get('select').setValue('2')
    await wrapper.get('input[type=time]').setValue('07:30')
    await (wrapper.vm as unknown as { save: () => Promise<unknown> }).save()
    expect(save).toHaveBeenCalledWith({ enabled: true, interval_days: 2, run_at: '07:30' }, true)
  })

  it('shows the next run and points to Manage when Telegram is not linked', async () => {
    mockApi({ enabled: true, next_run_at: '2026-12-11T07:00:00Z' })
    const wrapper = await (async () => {
      const w = mount(AutomationSettings, { global: { stubs: { RouterLink } } })
      await flushPromises()
      return w
    })()
    expect(wrapper.text()).toContain('Next run')
    expect(wrapper.get('a[href="/manage?section=notifications"]').text()).toBe('Add Telegram')
  })

  it('refuses to save when the schedule never loaded', async () => {
    vi.spyOn(api, 'getAutomation').mockRejectedValue(new Error('offline'))
    vi.spyOn(api, 'getNotifications').mockRejectedValue(new Error('offline'))
    const save = vi.spyOn(api, 'saveAutomation')
    const wrapper = mount(AutomationSettings, { global: { stubs: { RouterLink } } })
    await flushPromises()
    expect(wrapper.text()).toContain('Could not load the schedule.')
    await expect((wrapper.vm as unknown as { save: () => Promise<unknown> }).save()).rejects.toThrow('did not load')
    expect(save).not.toHaveBeenCalled()
  })
})
