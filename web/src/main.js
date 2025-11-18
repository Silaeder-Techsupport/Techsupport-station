import { createApp, reactive, provide, inject } from 'vue'
import App from './App.vue'
import axios from 'axios'
import { wsUrl, apiUrl } from './lib/api'
import i18n from './i18n'

// Simple store using provide/inject
const state = reactive({
    mixer: { channels: [] },
    files: [],
    playlist: { tracks: [], trash: [], current: null, started_at: null },
    obs: { scenes: [], current: null },
})

const StoreSymbol = Symbol('store')
export const useStore = () => inject(StoreSymbol)

const app = createApp(App)
app.use(i18n)
app.provide(StoreSymbol, state)
app.mount('#app')

// WebSocket connection to backend
async function refreshFiles() {
    try { const { data } = await axios.get(apiUrl('/api/files')); state.files = data.files } catch { }
}
try {
    const ws = new WebSocket(wsUrl())
    ws.onmessage = (ev) => {
        try {
            const msg = JSON.parse(ev.data)
            if (msg.event === 'mixer/state') state.mixer = msg.data
            if (msg.event === 'playlist/state') state.playlist = msg.data
            if (msg.event === 'files/updated') { refreshFiles() }
            if (msg.event === 'obs/state') state.obs = msg.data
        } catch { }
    }
    setInterval(() => ws.readyState === 1 && ws.send('ping'), 10000)
} catch { }
