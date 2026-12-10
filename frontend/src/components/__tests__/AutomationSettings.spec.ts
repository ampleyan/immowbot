import { describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import AutomationSettings from '../AutomationSettings.vue'
import { api } from '../../api.js'

function mockApi(available = true) {
  vi.spyOn(api, 'getAutomation').mockResolvedValue({ enabled: false, interval_days: 1, run_at: '08:00', last_run_at: null })
  vi.spyOn(api, 'getNotifications').mockResolvedValue({ telegram_available: available, telegram_chat_id: '' })
  return {
    saveAutomation: vi.spyOn(api, 'saveAutomation').mockResolvedValue({}),
    saveNotifications: vi.spyOn(api, 'saveNotifications').mockResolvedValue({}),
    testNotifications: vi.spyOn(api, 'testNotifications').mockResolvedValue({ ok: true }),
  }
}

describe('AutomationSettings', () => {
  it('saves a Rent schedule and Telegram chat ID', async () => {
    const calls = mockApi()
    const wrapper = mount(AutomationSettings, { props: { rental: true } })
    await flushPromises()

    await wrapper.get('input[type=checkbox]').setValue(true)
    await wrapper.get('select').setValue('2')
    await wrapper.get('input[type=time]').setValue('07:30')
    await wrapper.get('input[inputmode=numeric]').setValue('123456789')
    await wrapper.findAll('button')[0]!.trigger('click')
    await flushPromises()

    expect(calls.saveAutomation).toHaveBeenCalledWith({ enabled: true, interval_days: 2, run_at: '07:30' }, true)
    expect(calls.saveNotifications).toHaveBeenCalledWith('123456789')
    expect(wrapper.text()).toContain('Automatic search saved')
  })

  it('sends a Telegram test and explains when Telegram is not configured', async () => {
    const calls = mockApi()
    const wrapper = mount(AutomationSettings)
    await flushPromises()
    await wrapper.get('input[inputmode=numeric]').setValue('42424')
    await wrapper.findAll('button')[1]!.trigger('click')
    await flushPromises()
    expect(calls.testNotifications).toHaveBeenCalled()
    expect(wrapper.text()).toContain('Test message sent')

    vi.restoreAllMocks()
    mockApi(false)
    const unavailable = mount(AutomationSettings)
    await flushPromises()
    expect(unavailable.text()).toContain('Telegram is not configured on this server')
    expect(unavailable.findAll('button')).toHaveLength(1)
  })
})
