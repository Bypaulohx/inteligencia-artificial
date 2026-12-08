<!-- web/frontend/src/components/MapaCalor.vue -->
<script setup>
import { num, corCorrelacao } from '../utils'

defineProps({
  labels: { type: Array, default: () => [] },
  rotulos: { type: Array, default: () => [] },
  matriz: { type: Array, default: () => [] },
})
</script>

<template>
  <div class="overflow-x-auto">
    <table v-if="matriz.length" class="border-separate text-center text-xs" style="border-spacing: 3px">
      <thead>
        <tr>
          <th class="p-1"></th>
          <th v-for="(r, i) in rotulos" :key="'c' + i" class="p-1 font-medium text-slate-400">{{ r }}</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="(linha, i) in matriz" :key="'l' + i">
          <th class="whitespace-nowrap p-1 text-right font-medium text-slate-400">{{ rotulos[i] }}</th>
          <td
            v-for="(valor, j) in linha" :key="i + '-' + j"
            class="h-12 w-16 rounded-md font-semibold text-slate-100"
            :style="{ background: corCorrelacao(valor) }"
            :title="`${rotulos[i]} × ${rotulos[j]} = ${num(valor, 3)}`"
          >{{ num(valor, 2) }}</td>
        </tr>
      </tbody>
    </table>
    <p v-else class="text-sm text-slate-500">Correlação indisponível para o período selecionado.</p>
  </div>
</template>
