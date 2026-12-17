<script setup>
import { computed } from 'vue'
import { MONTHLY_PRICE } from './pricing.js'

const props = defineProps({ year: { type: Number, required: true } })
const emit = defineEmits(['buy'])
const price = computed(() => `$${((12 * MONTHLY_PRICE * 0.8) / 100).toFixed(2)}`)
</script>

<template>
  <aside class="year-preview">
    <h3>Preview of {{ props.year }}</h3>
    <p>A short look at the months ahead.</p>
    <button type="button" @click="emit('buy')">Unlock the full-year reading for {{ price }}</button>
  </aside>
</template>
