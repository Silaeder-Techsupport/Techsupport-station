<template>
  <div>
    <div class="lang-selector">
      <button @click="setLocale('en')" :class="{active: locale === 'en'}">EN</button>
      <button @click="setLocale('ru')" :class="{active: locale === 'ru'}">RU</button>
    </div>
    <div class="shell">
      <div class="panel">
        <h2>{{ t('mixer.title') }}</h2>
        <MixerPanel />
      </div>
      <div class="panel">
        <h2>{{ t('files.title') }}</h2>
        <FilesPanel />
      </div>
      <div class="panel">
        <h2>{{ t('playlist.title') }}</h2>
        <PlaylistPanel />
      </div>
      <div class="panel">
        <h2>{{ t('obs.title') }}</h2>
        <ObsPanel />
      </div>
    </div>
  </div>
</template>

<script setup>
import { useI18n } from 'vue-i18n'
import MixerPanel from './components/MixerPanel.vue'
import FilesPanel from './components/FilesPanel.vue'
import PlaylistPanel from './components/PlaylistPanel.vue'
import ObsPanel from './components/ObsPanel.vue'

const { t, locale } = useI18n()

function setLocale(lang) {
  locale.value = lang
  localStorage.setItem('locale', lang)
}
</script>

<style>
.lang-selector {
  position: fixed;
  top: 10px;
  right: 10px;
  display: flex;
  gap: 5px;
  z-index: 1000;
}
.lang-selector button {
  padding: 5px 12px;
  border: 1px solid #555;
  background: #222;
  color: #aaa;
  cursor: pointer;
  border-radius: 3px;
}
.lang-selector button.active {
  background: #007bff;
  color: white;
  border-color: #007bff;
}
.lang-selector button:hover {
  background: #333;
}
</style>
