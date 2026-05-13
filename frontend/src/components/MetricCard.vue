<template>
  <Card class="metric-card" :class="tone">
    <template #content>
      <div class="metric-head">
        <span>{{ title }}</span>
        <i class="pi pi-info-circle" :title="description" />
      </div>
      <strong>{{ value }}</strong>
      <small>{{ unit }}<template v-if="hint"> · {{ hint }}</template></small>
      <p v-if="description" class="metric-description">{{ description }}</p>
    </template>
  </Card>
</template>

<script setup lang="ts">
defineProps<{
  title: string
  value: string
  unit?: string
  hint?: string
  description?: string
  tone?: 'good' | 'warn' | 'bad' | 'accent' | ''
}>()
</script>
