import 'bootstrap/dist/css/bootstrap.css'
import 'bootstrap-vue-next/dist/bootstrap-vue-next.css'

import { createBootstrap } from 'bootstrap-vue-next'
import { createPinia } from 'pinia'
import { createApp } from 'vue'

import App from './App.vue'
import { initColorMode } from './colorMode'
import { i18n, initLanguage } from './i18n'
import router from './router'

initColorMode()
initLanguage()

const app = createApp(App)

app.use(createPinia())
app.use(router)
app.use(i18n)
app.use(createBootstrap())

app.mount('#app')
