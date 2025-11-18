<template>
  <div>
    <div class="dropzone" @dragover.prevent @drop.prevent="onDrop">
      {{ t('files.upload') }}
    </div>
      <div class="row" style="margin-top:8px">
        <input type="file" ref="fileInput" style="display:none" @change="onPick" />
        <button class="btn" @click="browse">{{ t('files.upload') }}</button>
      </div>
    <div style="margin-top:12px">
      <div v-for="f in state.files" :key="f" class="file" style="display:flex; align-items:center; justify-content:space-between; gap:8px;">
        <span>{{ f }}</span>
        <span>
          <button class="btn" @click="addToPlaylist(f)">{{ t('playlist.title') }}</button>
          <button class="btn" @click="del(f)">{{ t('files.delete') }}</button>
        </span>
      </div>
    </div>
    <div class="row" style="margin-top:10px">
      <button class="btn" @click="refresh">{{ t('obs.refresh') }}</button>
    </div>
  </div>
</template>
<script setup>
import axios from 'axios'
import { onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { useStore } from '../main'
import { apiUrl } from '../lib/api'

const { t } = useI18n()
const state = useStore()
const fileInput = ref(null)

async function refresh(){
  const { data } = await axios.get(apiUrl('/api/files'))
  state.files = data.files
}
async function onDrop(ev){
  const file = ev.dataTransfer.files[0]
  if(!file) return
  const form = new FormData()
  form.append('file', file)
  await axios.post(apiUrl('/api/upload'), form)
  await refresh()
}

async function del(name){
  await axios.delete(apiUrl(`/api/files/${encodeURIComponent(name)}`))
  await refresh()
}

async function addToPlaylist(name){
  const form = new FormData()
  form.append('name', name)
  await axios.post(apiUrl('/api/playlist/add'), form)
}

function browse(){ fileInput.value && fileInput.value.click() }
async function onPick(ev){ const f = ev.target.files?.[0]; if(!f) return; const form = new FormData(); form.append('file', f); await axios.post(apiUrl('/api/upload'), form); ev.target.value = ''; await refresh() }

onMounted(refresh)
</script>
