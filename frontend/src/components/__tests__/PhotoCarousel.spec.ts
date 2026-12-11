import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import PhotoCarousel from '../PhotoCarousel.vue'

const images = ['https://example.test/a.jpg', 'https://example.test/b.jpg', 'https://example.test/c.jpg']

describe('PhotoCarousel', () => {
  it('steps through every photo with buttons and arrow keys, wrapping at the ends', async () => {
    const wrapper = mount(PhotoCarousel, {
      props: { images, modelValue: 0, 'onUpdate:modelValue': (value: number) => wrapper.setProps({ modelValue: value } as never) },
    })
    expect(wrapper.find('img').attributes('src')).toBe(images[0])
    expect(wrapper.text()).toContain('1 / 3')

    await wrapper.get('.photo-carousel-next').trigger('click')
    expect(wrapper.find('img').attributes('src')).toBe(images[1])

    await wrapper.get('.photo-carousel').trigger('keydown', { key: 'ArrowLeft' })
    await wrapper.get('.photo-carousel').trigger('keydown', { key: 'ArrowLeft' })
    expect(wrapper.find('img').attributes('src')).toBe(images[2])
    expect(wrapper.text()).toContain('3 / 3')
  })

  it('moves to the next photo on a left swipe', async () => {
    const wrapper = mount(PhotoCarousel, {
      props: { images, modelValue: 0, 'onUpdate:modelValue': (value: number) => wrapper.setProps({ modelValue: value } as never) },
    })
    const root = wrapper.get('.photo-carousel').element
    const pointer = (type: string, clientX: number, clientY: number) => {
      const event = new Event(type, { bubbles: true })
      Object.assign(event, { clientX, clientY, pointerType: 'touch', button: 0 })
      root.dispatchEvent(event)
    }
    pointer('pointerdown', 200, 50)
    pointer('pointerup', 100, 55)
    await wrapper.vm.$nextTick()
    expect(wrapper.find('img').attributes('src')).toBe(images[1])
  })

  it('hides controls for a single photo', () => {
    const wrapper = mount(PhotoCarousel, { props: { images: images.slice(0, 1) } })
    expect(wrapper.find('.photo-carousel-btn').exists()).toBe(false)
    expect(wrapper.find('.photo-carousel-count').exists()).toBe(false)
  })
})
