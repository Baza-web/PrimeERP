import { createApp } from 'vue'
import { FrappeUI, setConfig, frappeRequest } from 'frappe-ui'
import './index.css'
import App from './App.vue'
import router from './router'
import { startTableLabels } from './tableLabels'

// The v1 resource API (createResource/createListResource) defaults to a bare
// fetch with no /api/method/ prefixing or CSRF header — wiring it to
// frappeRequest is what actually talks to Frappe correctly.
setConfig('resourceFetcher', frappeRequest)

const app = createApp(App)
app.use(FrappeUI)
app.use(router)
app.mount('#app')
startTableLabels()
