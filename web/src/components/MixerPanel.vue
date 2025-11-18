<template>
  <div>
    <div class="faders">
      <div v-for="(ch, i) in state.mixer.channels" :key="i" class="fader" :class="{ muted: ch.mute }">
        <div class="row" style="justify-content:center; margin-bottom:8px;">
          <button class="btn" @click="toggle(i)">{{ ch.mute ? t('mixer.unmute') : t('mixer.mute') }}</button>
        </div>
        <input type="range" min="0" max="1" step="0.01" :value="ch.level" @input="onSlide(i, $event)" />
        <div style="margin-top:6px; color:#a6bed4">{{ t('mixer.channel') }} {{ i+1 }}</div>
      </div>
    </div>
  </div>
</template>
<script setup>
import axios from 'axios'
import { useI18n } from 'vue-i18n'
import { useStore } from '../main'
import { apiUrl } from '../lib/api'

const { t } = useI18n()
const state = useStore()

function onSlide(i, ev) {
  const level = parseFloat(ev.target.value)
  const form = new FormData()
  form.append('level', String(level))
  axios.put(apiUrl(`/api/mixer/channel/${i}`), form)
}
function toggle(i) {
  const ch = state.mixer.channels[i]
  const form = new FormData()
  form.append('level', String(ch.level))
  form.append('mute', String(!ch.mute))
  axios.put(apiUrl(`/api/mixer/channel/${i}`), form)
}
</script>
