import { ref } from 'vue'

export const theme = ref(localStorage.getItem('theme') || 'default')

export function applyTheme() {
  document.documentElement.classList.toggle('theme-vlaams', theme.value === 'vlaams')
}

export function toggleTheme() {
  theme.value = theme.value === 'vlaams' ? 'default' : 'vlaams'
  localStorage.setItem('theme', theme.value)
  applyTheme()
}
