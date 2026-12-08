<!-- web/frontend/src/views/Comparacao.vue -->
<script setup>
import { computed } from 'vue'
import { store } from '../store'
import { CORES, num } from '../utils'
import Grafico from '../components/Grafico.vue'
import Alerta from '../components/Alerta.vue'

const m = computed(() => store.modelos || {})
const geral = computed(() => m.value.geral || [])
const porRecorte = computed(() => m.value.por_recorte || [])
const rotulos = computed(() => m.value.rotulos || {})

function nome(item) { return rotulos.value[item.modelo] || item.modelo }
function config(item) {
  const partes = []
  if (item.janela) partes.push(`janela ${item.janela}`)
  if (item.camadas) partes.push(`[${item.camadas.join(', ')}]`)
  if (item.unidades) partes.push(`${item.unidades} unid.`)
  if (item.epocas) partes.push(`${item.epocas} ép.`)
  return partes.length ? partes.join(' · ') : '—'
}

const nomes = computed(() => geral.value.map(nome))
const dsRmse = computed(() => [{
  label: 'RMSE (mm)',
  data: geral.value.map((g) => g.rmse),
  backgroundColor: geral.value.map((g, i) => g.modelo === m.value.melhor_modelo ? '#34d399' : CORES[i % CORES.length]),
  borderRadius: 4,
}])
const dsMae = computed(() => [{
  label: 'MAE (mm)',
  data: geral.value.map((g) => g.mae),
  backgroundColor: geral.value.map((g, i) => g.modelo === m.value.melhor_modelo ? '#34d399' : CORES[(i + 2) % CORES.length]),
  borderRadius: 4,
}])

const recortes = {
  maio_a_setembro: 'Maio a setembro (seca)',
  marco_abril_outubro_novembro: 'Março/abril/outubro/novembro (transição)',
}
</script>

<template>
  <div class="space-y-6">
    <div class="cartao border-sky-500/20 bg-sky-500/5 text-sm leading-6 text-slate-300">
      <p class="font-semibold text-white">Como ler as métricas</p>
      <p class="mt-1">
        <span class="font-semibold text-slate-200">MSE</span>, <span class="font-semibold text-slate-200">RMSE</span> e
        <span class="font-semibold text-slate-200">MAE</span> medem o erro em milímetros (menor é melhor). O
        <span class="font-semibold text-slate-200">MAPE condicional</span> é o <em>erro relativo médio</em> calculado
        apenas nos dias com precipitação ≥ 1 mm — <strong>não é porcentagem de acerto</strong>. Previsões negativas são
        limitadas a zero antes do cálculo e dias sem chuva não entram no MAPE (evita divisão por zero).
        <span class="font-semibold text-slate-200">Habilidade</span> = 1 − RMSE(modelo)/RMSE(referência); valores
        positivos indicam ganho sobre o baseline.
      </p>
    </div>

    <Alerta v-if="!m.disponivel" tipo="aviso" titulo="Sem métricas" :mensagem="m.aviso || 'Execute um treinamento.'" />

    <template v-if="geral.length">
      <div class="cartao">
        <div class="mb-4 flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 class="text-base font-semibold text-white">Métricas no conjunto de teste</h2>
            <p class="text-xs text-slate-500">Avaliação final · fonte: {{ m.fonte === 'treinamento_executado' ? 'treinamento executado' : 'resultados originais do projeto' }}</p>
          </div>
          <span class="selo bg-emerald-500/15 text-emerald-200">Melhor RMSE: {{ rotulos[m.melhor_modelo] || m.melhor_modelo }}</span>
        </div>
        <div class="overflow-x-auto">
          <table class="tabela">
            <thead>
              <tr>
                <th>Modelo</th><th>MSE</th><th>RMSE</th><th>MAE</th>
                <th>MAPE cond.</th><th>Hab. persist.</th><th>Hab. clima</th><th>Configuração</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="g in geral" :key="g.modelo" :class="g.modelo === m.melhor_modelo ? 'bg-sky-500/10' : ''">
                <td class="whitespace-nowrap font-medium text-white">
                  {{ nome(g) }}
                  <span v-if="g.modelo === m.melhor_modelo" class="ml-1 text-xs text-emerald-300">★</span>
                </td>
                <td>{{ num(g.mse, 2) }}</td>
                <td class="font-semibold text-white">{{ num(g.rmse, 2) }}</td>
                <td>{{ num(g.mae, 2) }}</td>
                <td>{{ num(g.mape_dias_com_pelo_menos_1mm, 3) }}</td>
                <td :class="g.habilidade_persistencia >= 0 ? 'text-emerald-300' : 'text-rose-300'">{{ num(g.habilidade_persistencia, 3) }}</td>
                <td :class="g.habilidade_climatologia >= 0 ? 'text-emerald-300' : 'text-rose-300'">{{ num(g.habilidade_climatologia, 3) }}</td>
                <td class="whitespace-nowrap text-xs text-slate-400">{{ config(g) }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>

      <div class="grid grid-cols-1 gap-6 xl:grid-cols-2">
        <div class="cartao">
          <h2 class="mb-4 text-base font-semibold text-white">RMSE por modelo (mm)</h2>
          <Grafico tipo="bar" :labels="nomes" :datasets="dsRmse" :altura="280"
            :opcoes="{ plugins: { legend: { display: false } } }" />
        </div>
        <div class="cartao">
          <h2 class="mb-4 text-base font-semibold text-white">MAE por modelo (mm)</h2>
          <Grafico tipo="bar" :labels="nomes" :datasets="dsMae" :altura="280"
            :opcoes="{ plugins: { legend: { display: false } } }" />
        </div>
      </div>

      <div class="cartao" v-if="porRecorte.length">
        <h2 class="mb-1 text-base font-semibold text-white">Desempenho por recorte sazonal</h2>
        <p class="mb-4 text-xs text-slate-500">Comparação entre período seco e de transição/chuvas</p>
        <div class="overflow-x-auto">
          <table class="tabela">
            <thead><tr><th>Recorte</th><th>Modelo</th><th>Dias</th><th>RMSE</th><th>MAE</th><th>MAPE cond.</th></tr></thead>
            <tbody>
              <tr v-for="(r, i) in porRecorte" :key="i">
                <td class="whitespace-nowrap text-xs text-slate-400">{{ recortes[r.recorte] || r.recorte }}</td>
                <td class="font-medium text-white">{{ rotulos[r.modelo] || r.modelo }}</td>
                <td>{{ r.dias }}</td>
                <td>{{ num(r.rmse, 2) }}</td>
                <td>{{ num(r.mae, 2) }}</td>
                <td>{{ num(r.mape_dias_com_pelo_menos_1mm, 3) }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </template>
  </div>
</template>
