import { afterEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import NotificationSettings from '../NotificationSettings.vue'
import { api } from '../../api.js'

afterEach(() => vi.restoreAllMocks())

describe('NotificationSettings', () => {
  it('saves a Telegram chat ID and sends a test message', async () => {
    vi.spyOn(api, 'getNotifications').mockResolvedValue({ telegram_available: true, telegram_chat_id: '' })
    const save = vi.spyOn(api, 'saveNotifications').mockResolvedValue({})
    const test = vi.spyOn(api, 'testNotifications').mockResolvedValue({ ok: true })
    const wrapper = mount(NotificationSettings)
    await flushPromises()
    await wrapper.get('input').setValue(' 123456789 ')
    await wrapper.findAll('button')[0]!.trigger('click')
    await flushPromises()
    expect(save).toHaveBeenCalledWith('123456789')
    expect(wrapper.text()).toContain('Telegram chat saved.')
    await wrapper.findAll('button')[1]!.trigger('click')
    await flushPromises()
    expect(test).toHaveBeenCalled()
    expect(wrapper.text()).toContain('Test message sent')
  })

  it('shows the server error from a rejected test message', async () => {
    vi.spyOn(api, 'getNotifications').mockResolvedValue({ telegram_available: true, telegram_chat_id: '42424' })
    vi.spyOn(api, 'saveNotifications').mockResolvedValue({})
    vi.spyOn(api, 'testNotifications').mockRejectedValue(new Error(JSON.stringify({ detail: 'Telegram rejected the message.' })))
    const wrapper = mount(NotificationSettings)
    await flushPromises()
    await wrapper.findAll('button')[1]!.trigger('click')
    await flushPromises()
    expect(wrapper.get('[role=alert]').text()).toBe('Telegram rejected the message.')
  })

  it('explains when the server has no Telegram bot', async () => {
    vi.spyOn(api, 'getNotifications').mockResolvedValue({ telegram_available: false, telegram_chat_id: '' })
    const wrapper = mount(NotificationSettings)
    await flushPromises()
    expect(wrapper.text()).toContain('Telegram is not set up on this server')
    expect(wrapper.find('input').exists()).toBe(false)
  })
})
