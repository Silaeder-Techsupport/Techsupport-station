<template>
  <div>
    <div class="row" style="gap:12px; flex-wrap:wrap;">
      <button
        v-for="s in state.obs.scenes"
        :key="s"
        class="btn"
        :class="{ primary: s===state.obs.current }"
        @click="switchTo(s)">
        {{ s }}
      </button>
      <button class="btn" title="Fetch latest scenes" @click="fetchScenes">Refresh Scenes</button>
    </div>
    <div style="margin-top:12px; display:flex; align-items:center; gap:12px;">
      <img :src="previewSrc" alt="OBS Preview" @error="onImgError" style="max-width:320px; max-height:180px; border:1px solid #333;"/>
      <button class="btn" @click="bump">Refresh Preview</button>
    </div>
  </div>
</template>
<script setup>
import { ref, onMounted, watch, computed } from 'vue'
import { useStore } from '../main'
import { apiUrl } from '../lib/api'
const state = useStore()
const api = apiUrl
const tick = ref(Date.now())
const previewSrc = computed(() => `${api('/api/obs/preview-image')}?t=${tick.value}`)
async function switchTo(scene){
  const form = new FormData()
  form.append('scene', scene)
  await fetch(api('/api/obs/switch'), { method:'POST', body: form })
  bump()
}
async function fetchScenes(){
  try {
    const res = await fetch(api('/api/obs/scenes'))
    const data = await res.json()
    state.obs = data
    bump()
  } catch {}
}
function bump(){ tick.value = Date.now() }
function onImgError(ev){
  const current = state.obs.current || 'Scene'
  const svg = `<svg xmlns='http://www.w3.org/2000/svg' width='640' height='360'><rect width='100%' height='100%' fill='#ffffff'/><text x='50%' y='50%' dominant-baseline='middle' text-anchor='middle' font-family='sans-serif' font-size='24' fill='#000000'>No preview - ${current}</text></svg>`
  const b64 = btoa(unescape(encodeURIComponent(svg)))
  ev.target.src = `data:image/svg+xml;base64,${b64}`
}
onMounted(() => { bump(); fetchScenes() })
watch(() => state.obs.current, () => { bump() })
</script>
