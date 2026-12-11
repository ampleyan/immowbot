import './style.css'
import './makelaartje.css'
import '@vueform/slider/themes/default.css'
import { createApp } from 'vue'
import App from './App.vue'
import router from './router'

createApp(App).use(router).mount('#app')
