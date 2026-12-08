<!-- web/frontend/src/components/Grafico.vue -->
<script setup>
import { ref, onMounted, onBeforeUnmount, watch, nextTick } from 'vue'
import { Chart } from 'chart.js'

const props = defineProps({
  tipo: { type: String, default: 'line' }, // 'line' | 'bar'
  labels: { type: Array, default: () => [] },
  datasets: { type: Array, default: () => [] },
  opcoes: { type: Object, default: () => ({}) },
  altura: { type: Number, default: 280 },
})

const canvas = ref(null)
let grafico = null

function mesclar(base, extra) {
  const saida = { ...base }
  for (const [chave, valor] of Object.entries(extra || {})) {
    if (
      valor && typeof valor === 'object' && !Array.isArray(valor) &&
      saida[chave] && typeof saida[chave] === 'object' && !Array.isArray(saida[chave])
    ) {
      saida[chave] = mesclar(saida[chave], valor)
    } else {
      saida[chave] = valor
    }
  }
  return saida
}

function opcoesBase() {
  return {
    responsive: true,
    maintainAspectRatio: false,
    interaction: { mode: 'index', intersect: false },
    animation: { duration: 300 },
    plugins: {
      legend: {
        position: 'top',
        labels: { color: '#cbd5e1', usePointStyle: true, pointStyle: 'circle', padding: 14, boxWidth: 8 },
      },
      tooltip: {
        backgroundColor: 'rgba(15, 23, 42, 0.95)',
        borderColor: 'rgba(56, 189, 248, 0.4)',
        borderWidth: 1,
        titleColor: '#e2e8f0',
        bodyColor: '#cbd5e1',
        padding: 10,
      },
    },
    scales: {
      x: {
        ticks: { color: '#94a3b8', maxTicksLimit: 12, maxRotation: 0, autoSkip: true },
        grid: { color: 'rgba(148,163,184,0.06)' },
      },
      y: {
        beginAtZero: true,
        ticks: { color: '#94a3b8' },
        grid: { color: 'rgba(148,163,184,0.12)' },
      },
    },
  }
}

function renderizar() {
  if (grafico) { grafico.destroy(); grafico = null }
  if (!canvas.value || !props.labels.length) return
  grafico = new Chart(canvas.value, {
    type: props.tipo,
    data: { labels: props.labels, datasets: props.datasets },
    options: mesclar(opcoesBase(), props.opcoes),
  })
}

onMounted(renderizar)
onBeforeUnmount(() => { if (grafico) grafico.destroy() })
watch(
  () => [props.tipo, props.labels, props.datasets, props.opcoes],
  async () => { await nextTick(); renderizar() },
  { deep: true }
)
</script>

<template>
  <div :style="{ height: altura + 'px', position: 'relative' }">
    <canvas ref="canvas"></canvas>
  </div>
</template>
