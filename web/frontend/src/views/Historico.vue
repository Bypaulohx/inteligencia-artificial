<!-- web/frontend/src/views/Historico.vue -->
<script setup>
import { ref, computed, onMounted } from 'vue'
import { api } from '../api'
import { store } from '../store'
import { CORES, linhaDataset, mesBR, num, dataBR } from '../utils'
import Grafico from '../components/Grafico.vue'
import MapaCalor from '../components/MapaCalor.vue'
import Alerta from '../components/Alerta.vue'

const dados = ref(null)
const carregando = ref(false)
const erro = ref(null)
const inicio = ref('')
const fim = ref('')

function padrao() {
  const p = store.saude?.periodo
  if (!p) return
  fim.value = p.fim
  const ini = new Date(p.fim + 'T00:00:00')
  ini.setDate(ini.getDate() - 365)
  inicio.value = ini.toISOString().slice(0, 10) < p.inicio ? p.inicio : ini.toISOString().slice(0, 10)
}

function todoPeriodo() {
  const p = store.saude?.periodo
  if (!p) return
  inicio.value = p.inicio
  fim.value = p.fim
  aplicar()
}

async function aplicar() {
  carregando.value = true
  erro.value = null
  try {
    dados.value = await api.historico({ inicio: inicio.value, fim: fim.value })
  } catch (e) {
    erro.value = e.message
    dados.value = null
  } finally {
    carregando.value = false
  }
}

onMounted(() => { padrao(); aplicar() })

const diaria = computed(() => dados.value?.diaria || [])
const mensal = computed(() => dados.value?.mensal || [])
const correlacao = computed(() => dados.value?.correlacao || { labels: [], rotulos: [], matriz: [] })

const labelsDiaria = computed(() => diaria.value.map((d) => d.data))
const dsPrecipDiaria = computed(() => [{
  label: 'Precipitação (mm)',
  data: diaria.value.map((d) => d.precipitacao_mm),
  backgroundColor: 'rgba(56, 189, 248, 0.7)',
  borderColor: '#38bdf8', borderWidth: 1, borderRadius: 2,
}])

const dsMensal = computed(() => [{
  label: 'Precipitação acumulada (mm)',
  data: mensal.value.map((d) => d.precipitacao_mm),
  backgroundColor: 'rgba(129, 140, 248, 0.75)',
  borderColor: '#818cf8', borderWidth: 1, borderRadius: 4,
}])

const dsTempUmidade = computed(() => [
  linhaDataset('Temperatura (°C)', diaria.value.map((d) => d.temperatura_c), CORES[3], { yAxisID: 'y' }),
  linhaDataset('Umidade (%)', diaria.value.map((d) => d.umidade_pct), CORES[0], { yAxisID: 'y1' }),
])
const opcoesTempUmidade = {
  scales: {
    y: { beginAtZero: false, position: 'left', title: { display: true, text: '°C', color: '#94a3b8' } },
    y1: {
      beginAtZero: false, position: 'right',
      title: { display: true, text: '%', color: '#94a3b8' },
      grid: { drawOnChartArea: false },
    },
  },
}
</script>

<template>
  <div class="space-y-6">
    <!-- filtros -->
    <div class="cartao">
      <div class="flex flex-wrap items-end gap-4">
        <div>
          <label class="rotulo mb-1 block">Data inicial</label>
          <input v-model="inicio" type="date" class="campo" :min="store.saude?.periodo?.inicio" :max="store.saude?.periodo?.fim" />
        </div>
        <div>
          <label class="rotulo mb-1 block">Data final</label>
          <input v-model="fim" type="date" class="campo" :min="store.saude?.periodo?.inicio" :max="store.saude?.periodo?.fim" />
        </div>
        <button class="botao" :disabled="carregando" @click="aplicar">{{ carregando ? 'Carregando…' : 'Aplicar filtro' }}</button>
        <button class="botao-suave" @click="todoPeriodo">Todo o período</button>
        <div class="ml-auto text-xs text-slate-500" v-if="store.saude?.periodo">
          Disponível: {{ dataBR(store.saude.periodo.inicio) }} – {{ dataBR(store.saude.periodo.fim) }}
        </div>
      </div>
    </div>

    <Alerta v-if="erro" tipo="erro" titulo="Erro ao carregar" :mensagem="erro" />

    <div v-if="dados && diaria.length === 0" class="cartao">
      <p class="text-sm text-slate-400">Nenhuma observação no período selecionado.</p>
    </div>

    <template v-if="diaria.length">
      <div class="cartao">
        <h2 class="mb-1 text-base font-semibold text-white">Precipitação diária</h2>
        <p class="mb-4 text-xs text-slate-500">{{ diaria.length }} dias no período (mm)</p>
        <Grafico tipo="bar" :labels="labelsDiaria" :datasets="dsPrecipDiaria" :altura="260" />
      </div>

      <div class="grid grid-cols-1 gap-6 xl:grid-cols-2">
        <div class="cartao">
          <h2 class="mb-1 text-base font-semibold text-white">Precipitação mensal acumulada</h2>
          <p class="mb-4 text-xs text-slate-500">Soma mensal (mm)</p>
          <Grafico v-if="mensal.length" tipo="bar"
            :labels="mensal.map((d) => mesBR(d.mes))" :datasets="dsMensal" :altura="260" />
        </div>
        <div class="cartao">
          <h2 class="mb-1 text-base font-semibold text-white">Temperatura e umidade</h2>
          <p class="mb-4 text-xs text-slate-500">Médias diárias · eixos independentes</p>
          <Grafico tipo="line" :labels="labelsDiaria" :datasets="dsTempUmidade" :opcoes="opcoesTempUmidade" :altura="260" />
        </div>
      </div>

      <div class="cartao">
        <h2 class="mb-1 text-base font-semibold text-white">Correlação entre variáveis</h2>
        <p class="mb-4 text-xs text-slate-500">Coeficiente de Pearson calculado sobre o período filtrado (azul = positiva, vermelho = negativa)</p>
        <MapaCalor :labels="correlacao.labels" :rotulos="correlacao.rotulos" :matriz="correlacao.matriz" />
      </div>
    </template>
  </div>
</template>
