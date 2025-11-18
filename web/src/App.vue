<template>
  <div>
    <div class="shell">
      <div class="panel">
        <h2>MIXER</h2>
        <MixerPanel />
      </div>
      <div class="panel">
        <h2>FILES</h2>
        <FilesPanel />
      </div>
      <div class="panel">
        <h2>PLAYLIST</h2>
        <PlaylistPanel />
      </div>
      <div class="panel">
        <h2>OBS SCENES</h2>
        <ObsPanel />
      </div>
    </div>
  </div>
</template>

<script setup>
import MixerPanel from './components/MixerPanel.vue'
import FilesPanel from './components/FilesPanel.vue'
import PlaylistPanel from './components/PlaylistPanel.vue'
import ObsPanel from './components/ObsPanel.vue'
</script>
