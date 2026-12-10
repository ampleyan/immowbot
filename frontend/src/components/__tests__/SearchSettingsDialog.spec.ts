import { afterEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import SearchSettingsDialog from '../SearchSettingsDialog.vue'
import { api } from '../../api.js'

const RouterLink = { template: '<a :href="to"><slot /></a>', props: ['to'] }

function mountDialog(props = {}) {
  vi.spyOn(api, 'getAutomation').mockResolvedValue({ enabled: false, interval_days: 1, run_at: '08:00', last_run_at: null, next_run_at: null })
  vi.spyOn(api, 'getNotifications').mockResolvedValue({ telegram_available: true, telegram_chat_id: '' })
  return mount(SearchSettingsDialog, {
    props: { title: 'Buy search settings', ...props },
    slots: { filters: '<p>filter fields</p>', sources: '<p>source fields</p>' },
    global: { stubs: { RouterLink } },
  })
}

afterEach(() => vi.restoreAllMocks())

describe('SearchSettingsDialog', () => {
  it('groups settings into Filters, Sources and Schedule and alerts tabs', async () => {
    const wrapper = mountDialog()
    await flushPromises()
    const tabs = wrapper.findAll('[role=tab]')
    expect(tabs.map(tab => tab.text())).toEqual(['Filters', 'Sources', 'Schedule and alerts'])
    const shown = (id: string) => (wrapper.get(id).element as HTMLElement).style.display !== 'none'
    expect(shown('#settings-panel-filters')).toBe(true)
    expect(shown('#settings-panel-sources')).toBe(false)
    await tabs[1]!.trigger('click')
    expect(shown('#settings-panel-sources')).toBe(true)
    expect(tabs[1]!.attributes('aria-selected')).toBe('true')
  })

  it('has one Save and one Save and run action', async () => {
    const wrapper = mountDialog()
    await flushPromises()
    const buttons = wrapper.findAll('.settings-dialog-actions button')
    expect(buttons.map(button => button.text())).toEqual(['Save', 'Save and run search'])
    await buttons[0]!.trigger('click')
    await buttons[1]!.trigger('click')
    expect(wrapper.emitted('save')).toHaveLength(1)
    expect(wrapper.emitted('run')).toHaveLength(1)
  })

  it('disables actions while busy and announces failures as alerts', async () => {
    const wrapper = mountDialog({ busy: true, message: 'Could not save', failed: true })
    await flushPromises()
    expect(wrapper.findAll('.settings-dialog-actions button').every(button => button.attributes('disabled') !== undefined)).toBe(true)
    expect(wrapper.get('[role=alert]').text()).toBe('Could not save')
  })
})
