import 'bootstrap/dist/css/bootstrap.css'
import 'bootstrap-vue-next/dist/bootstrap-vue-next.css'
import 'bootstrap-icons/font/bootstrap-icons.css'
import './assets/theme.css'

import { createBootstrap } from 'bootstrap-vue-next'
import { createPinia } from 'pinia'
import { createApp } from 'vue'

import { setUnauthorizedHandler } from './api/client'
import App from './App.vue'
import { initColorMode } from './colorMode'
import { i18n, initLanguage } from './i18n'
import router from './router'
import { createLoginRedirect } from './router/loginRedirect'
import { useAuthStore } from './stores/auth'

initColorMode()
initLanguage()

const app = createApp(App)

app.use(createPinia())
app.use(router)
app.use(i18n)
app.use(createBootstrap())

// The session ended on the server (e.g. after 12 hours): back to the login, then to where the user was
const toLogin = createLoginRedirect(router)
setUnauthorizedHandler(() => {
  useAuthStore().forget()
  toLogin()
})

app.mount('#app')
