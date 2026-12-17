<script setup>
import { computed } from 'vue'
import { formatPrice, yearPrice } from './pricing.js'

const emit = defineEmits(['buy'])
const price = computed(() => formatPrice(yearPrice(12)))
</script>

<template>
  <section class="home-card">
    <h2>Your year ahead</h2>
    <p>Twelve months of readings, one payment.</p>
    <button type="button" @click="emit('buy')">Unlock the full-year reading for {{ price }}</button>
  </section>
</template>
