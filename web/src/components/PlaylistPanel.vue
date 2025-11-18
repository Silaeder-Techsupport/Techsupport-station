<template>
    <div>
      <div style="color:#9fb4c9; margin-bottom:8px">{{ t('playlist.queue') }}</div>
      <ul class="playlist" ref="listEl">
        <li v-for="(t, i) in state.playlist.tracks" :key="t.name" :data-id="i">
          <span>{{ t.name }}</span>
          <span>
            <button class="btn" @click="play(i)">{{ t('playlist.play') }}</button>
            <button class="btn" :title="t('playlist.trash')" @click="toTrash(i)">🗑</button>
          </span>
        </li>
      </ul>
      <div class="row">
        <select class="select" v-model="newTrack">
          <option value="" disabled>{{ t('files.upload') }}…</option>
          <option v-for="f in filesOptions" :key="f" :value="f">{{ f }}</option>
        </select>
        <button class="btn primary" @click="add">{{ t('playlist.play') }}</button>
        <button class="btn" @click="stop">{{ t('playlist.stop') }}</button>
      </div>
      <div style="margin-top:16px">
        <div style="color:#9fb4c9; margin-bottom:8px">{{ t('playlist.trash') }}</div>
        <ul class="playlist">
          <li v-for="(t, i) in (state.playlist.trash || [])" :key="t.name + i">
            <span>{{ t.name }}</span>
            <span>
              <button class="btn" :title="t('playlist.restore')" @click="restore(i)">↩</button>
            </span>
          </li>
        </ul>
        <button class="btn" @click="emptyTrash" :disabled="!(state.playlist.trash && state.playlist.trash.length)">{{ t('playlist.empty') }}</button>
      </div>
    </div>
</template>
<script setup>
import axios from 'axios'
import Sortable from 'sortablejs'
import { onMounted, ref, computed } from 'vue'
import { useI18n } from 'vue-i18n'
import { useStore } from '../main'
import { apiUrl } from '../lib/api'

const { t } = useI18n()
const state = useStore()
const listEl = ref()
let sortable
const newTrack = ref('')
const api = apiUrl
const filesOptions = computed(()=> state.files || [])

function initDnD(){
  if(!listEl.value) return
  sortable = Sortable.create(listEl.value, {
    animation: 150,
    dataIdAttr: 'data-id',
    onEnd: async ()=>{
      const order = sortable.toArray().map((n)=>parseInt(n,10))
      await axios.post(api('/api/playlist/reorder'), order)
    }
  })
}
async function add(){
  if(!newTrack.value) return
  const form = new FormData()
  form.append('name', newTrack.value)
  await axios.post(api('/api/playlist/add'), form)
  newTrack.value = ''
}
async function play(i){
  const form = new FormData()
  form.append('index', String(i))
  await axios.post(api('/api/playlist/play'), form)
}
async function stop(){
  await axios.post(api('/api/playlist/stop'))
}
async function toTrash(i){
  const form = new FormData()
  form.append('index', String(i))
  await axios.post(api('/api/playlist/trash'), form)
}
async function restore(i){
  const form = new FormData()
  form.append('trash_index', String(i))
  await axios.post(api('/api/playlist/restore'), form)
}
async function emptyTrash(){
  await axios.post(api('/api/playlist/empty_trash'))
}

onMounted(initDnD)
</script>
