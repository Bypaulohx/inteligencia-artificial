<!-- web/frontend/src/views/PrevisaoView.vue -->
<script setup>
import { computed } from 'vue'
import { store } from '../store'
import { CORES, linhaDataset, num, dataBR } from '../utils'
import CartaoKPI from '../components/CartaoKPI.vue'
import Grafico from '../components/Grafico.vue'
import Alerta from '../components/Alerta.vue'

const p = computed(() => store.previsao || {})
const ordem = ['persistencia', 'climatologia_mensal', 'regressao_linear', 'dense', 'mlp', 'lstm']
const rotulos = {
  persistencia: 'Persistência', climatologia_mensal: 'Climatologia mensal',
  regressao_linear: 'Regressão Linear', dense: 'Dense', mlp: 'MLP', lstm: 'LSTM',
}

const porModelo = computed(() => {
  const mapa = p.value.por_modelo || {}
  return Object.keys(mapa)
    .sort((a, b) => (ordem.indexOf(a) - ordem.indexOf(b)))
    .map((nome) => ({ nome, rotulo: rotulos[nome] || nome, ...mapa[nome] }))
})

const historico = computed(() => p.value.historico_utilizado || [])
const comparacao = computed(() => p.value.comparacao_teste || {})
const temComparacao = computed(() => comparacao.value.disponivel && (comparacao.value.datas || []).length)

const dsComparacao = computed(() => {
  if (!temComparacao.value) return []
  const conjuntos = [
    linhaDataset('Observado', comparacao.value.real, '#e2e8f0', { borderWidth: 2.4, pointRadius: 0 }),
  ]
  let i = 0
  for (const nome of ordem) {
    if (comparacao.value[nome]) {
      conjuntos.push(linhaDataset(rotulos[nome], comparacao.value[nome], CORES[i % CORES.length]))
      i++
    }
  }
  return conjuntos
})

const avisos = computed(() => p.value.avisos || [])
</script>

<template>
  <div class="space-y-6">
    <!-- destaque da previsão -->
    <div class="grid grid-cols-1 gap-6 lg:grid-cols-3">
      <div class="cartao lg:col-span-2 bg-gradient-to-br from-sky-500/15 via-slate-900/70 to-slate-900/70 ring-1 ring-sky-500/40">
        <span class="rotulo">Previsão para o próximo dia</span>
        <div class="mt-3 flex flex-wrap items-end gap-4">
          <div>
            <div class="text-5xl font-extrabold tracking-tight text-white">
              {{ num(p.estimativa_mm, 1) }} <span class="text-2xl font-semibold text-sky-300">mm</span>
            </div>
            <p class="mt-1 text-sm text-slate-400">Precipitação estimada</p>
          </div>
          <div class="mb-1 border-l border-slate-700 pl-4">
            <p class="text-lg font-semibold text-white">{{ dataBR(p.data_prevista) }}</p>
            <p class="text-xs text-slate-400">Data prevista (após {{ dataBR(p.ultima_observacao) }})</p>
          </div>
        </div>
        <div class="mt-5 flex flex-wrap gap-2">
          <span class="selo bg-sky-500/15 text-sky-200">Modelo: {{ p.melhor_modelo_rotulo || '—' }}</span>
          <span class="selo bg-slate-800 text-slate-300">RMSE do modelo: {{ num(p.melhor_rmse, 2) }} mm</span>
        </div>
      </div>
      <div class="flex flex-col gap-4">
        <CartaoKPI rotulo="Modelo utilizado" :valor="p.melhor_modelo_rotulo || '—'" icone="🏆" tom="amber" />
        <CartaoKPI rotulo="Histórico utilizado" :valor="`${p.janela_maxima ?? 0} dias`"
          sub="Últimas observações reais" icone="📅" tom="sky" />
      </div>
    </div>

    <Alerta v-for="(aviso, i) in avisos" :key="i" tipo="aviso" titulo="Atenção" :mensagem="aviso" />

    <!-- previsões por modelo -->
    <div class="cartao">
      <h2 class="mb-1 text-base font-semibold text-white">Previsões por modelo</h2>
      <p class="mb-4 text-xs text-slate-500">Estimativas para {{ dataBR(p.data_prevista) }} a partir das mesmas observações reais</p>
      <div class="overflow-x-auto">
        <table class="tabela">
          <thead>
            <tr>
              <th>Modelo</th><th>Precipitação estimada</th><th>Janela</th><th>Tipo</th><th>Status</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="m in porModelo" :key="m.nome"
              :class="m.nome === p.melhor_modelo ? 'bg-sky-500/10' : ''">
              <td class="font-medium text-white">
                {{ m.rotulo }}
                <span v-if="m.nome === p.melhor_modelo" class="ml-2 selo bg-amber-500/15 text-amber-200">melhor RMSE</span>
              </td>
              <td>{{ m.mm === null || m.mm === undefined ? '—' : num(m.mm, 2) + ' mm' }}</td>
              <td>{{ m.janela ? m.janela + ' dias' : '—' }}</td>
              <td class="capitalize">{{ m.tipo }}</td>
              <td>
                <span v-if="m.treinado" class="selo bg-emerald-500/15 text-emerald-200">disponível</span>
                <span v-else class="selo bg-slate-700 text-slate-400">não treinado</span>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>

    <!-- histórico utilizado -->
    <div class="cartao">
      <h2 class="mb-1 text-base font-semibold text-white">Histórico utilizado na previsão</h2>
      <p class="mb-4 text-xs text-slate-500">Observações reais que alimentam os modelos (últimos {{ p.janela_maxima }} dias)</p>
      <div class="overflow-x-auto">
        <table class="tabela">
          <thead>
            <tr><th>Data</th><th>Precip. (mm)</th><th>Temp. (°C)</th><th>Umidade (%)</th><th>Pressão (mb)</th><th>Vento (m/s)</th></tr>
          </thead>
          <tbody>
            <tr v-for="linha in historico" :key="linha.data">
              <td class="whitespace-nowrap font-medium text-white">{{ dataBR(linha.data) }}</td>
              <td>{{ num(linha.precipitacao_mm, 1) }}</td>
              <td>{{ num(linha.temperatura_c, 1) }}</td>
              <td>{{ num(linha.umidade_pct, 1) }}</td>
              <td>{{ num(linha.pressao_mb, 1) }}</td>
              <td>{{ num(linha.vento_ms, 2) }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>

    <!-- comparação observado x previsto -->
    <div class="cartao">
      <h2 class="mb-1 text-base font-semibold text-white">Observado × previsto (conjunto de teste)</h2>
      <p class="mb-4 text-xs text-slate-500">
        Avaliação final cronológica · {{ (comparacao.datas || []).length }} dias · clique na legenda para ocultar modelos
      </p>
      <Grafico v-if="temComparacao" tipo="line" :labels="comparacao.datas" :datasets="dsComparacao" :altura="320"
        :opcoes="{ plugins: { legend: { position: 'bottom' } } }" />
      <Alerta v-else tipo="aviso" titulo="Comparação indisponível"
        mensagem="Execute um treinamento para gerar as previsões do conjunto de teste." />
    </div>
  </div>
</template>
