<!-- web/frontend/src/views/Dashboard.vue -->
<script setup>
import { ref, computed, onMounted } from 'vue'
import { api } from '../api'
import { store } from '../store'
import { num, dataBR } from '../utils'
import CartaoKPI from '../components/CartaoKPI.vue'
import Grafico from '../components/Grafico.vue'
import Alerta from '../components/Alerta.vue'
import PainelTempoReal from '../components/PainelTempoReal.vue'

const historico = ref(null)
const carregandoGrafico = ref(false)

const resumo = computed(() => store.dashboard?.resumo || {})
const previsao = computed(() => store.dashboard?.previsao_proximo_dia || {})
const melhor = computed(() => store.dashboard?.melhor_modelo || {})
const avisos = computed(() => store.dashboard?.avisos || [])

async function carregarRecente() {
  if (!store.saude?.periodo?.fim) return
  const fim = store.saude.periodo.fim
  const ini = new Date(fim + 'T00:00:00')
  ini.setDate(ini.getDate() - 120)
  carregandoGrafico.value = true
  try {
    historico.value = await api.historico({ inicio: ini.toISOString().slice(0, 10), fim })
  } catch { historico.value = null }
  finally { carregandoGrafico.value = false }
}

onMounted(carregarRecente)

const labelsRecentes = computed(() => (historico.value?.diaria || []).map((d) => d.data))
const dadosRecentes = computed(() => [
  {
    label: 'Precipitação diária (mm)',
    data: (historico.value?.diaria || []).map((d) => d.precipitacao_mm),
    backgroundColor: 'rgba(56, 189, 248, 0.65)',
    borderColor: '#38bdf8',
    borderWidth: 1,
    borderRadius: 2,
  },
])
</script>

<template>
  <div class="space-y-6">
    <!-- faixa de contexto -->
    <div class="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-slate-800 bg-slate-900/50 px-5 py-3">
      <div class="text-sm text-slate-300">
        <span class="font-semibold text-white">Estação A009 · Palmas/TO</span>
        <span class="mx-2 text-slate-600">|</span>
        Fonte: INMET · dados históricos reais
      </div>
      <div class="text-xs text-slate-400" v-if="store.saude?.periodo">
        Período: {{ dataBR(store.saude.periodo.inicio) }} – {{ dataBR(store.saude.periodo.fim) }}
        · {{ store.saude.registros }} dias
      </div>
    </div>

    <!-- Integração meteorológica em tempo real (Open-Meteo) -->
    <PainelTempoReal />

    <div class="flex items-center gap-3 pt-2">
      <h2 class="whitespace-nowrap text-xs font-semibold uppercase tracking-wider text-slate-500">
        Série histórica · INMET (2016–2019)
      </h2>
      <div class="h-px flex-1 bg-slate-800"></div>
    </div>

    <!-- KPIs -->
    <div class="grid grid-cols-2 gap-4 md:grid-cols-3 xl:grid-cols-4">
      <CartaoKPI rotulo="Precipitação acumulada" :valor="num(resumo.precipitacao_acumulada_mm, 1)" unidade="mm"
        :sub="`${resumo.dias ?? 0} dias · ${resumo.dias_com_chuva ?? 0} com chuva`" icone="🌧️" tom="sky" />
      <CartaoKPI rotulo="Temperatura média" :valor="num(resumo.temperatura_media_c, 1)" unidade="°C"
        sub="Média das médias diárias" icone="🌡️" tom="amber" />
      <CartaoKPI rotulo="Umidade média" :valor="num(resumo.umidade_media_pct, 1)" unidade="%"
        sub="Umidade relativa do ar" icone="💧" tom="sky" />
      <CartaoKPI rotulo="Pressão média" :valor="num(resumo.pressao_media_mb, 1)" unidade="mb"
        sub="Nível da estação" icone="📈" tom="violet" />
      <CartaoKPI rotulo="Velocidade do vento" :valor="num(resumo.vento_medio_ms, 2)" unidade="m/s"
        sub="Média diária" icone="🌬️" tom="emerald" />
      <CartaoKPI rotulo="Previsão do próximo dia" :valor="num(previsao.estimativa_mm, 1)" unidade="mm"
        :sub="`${dataBR(previsao.data_prevista)} · ${previsao.melhor_modelo_rotulo || '—'}`"
        icone="🔮" tom="violet" destaque />
      <CartaoKPI rotulo="Melhor modelo" :valor="melhor.rotulo || '—'"
        :sub="`Menor RMSE no teste: ${num(melhor.rmse, 2)} mm`" icone="🏆" tom="amber" destaque />
      <CartaoKPI rotulo="Modelos treinados" :valor="store.dashboard?.modelos_treinados ? 'Sim' : 'Não'"
        :sub="store.saude?.fonte_metricas === 'treinamento_executado' ? 'Resultados do treinamento' : 'Métricas originais do projeto'"
        icone="🧠" tom="sky" />
    </div>

    <!-- gráfico -->
    <div class="cartao">
      <div class="mb-4 flex items-center justify-between">
        <div>
          <h2 class="text-base font-semibold text-white">Precipitação diária recente</h2>
          <p class="text-xs text-slate-500">Últimos 120 dias de observações reais (mm)</p>
        </div>
        <span v-if="carregandoGrafico" class="text-xs text-slate-500">carregando…</span>
      </div>
      <Grafico v-if="labelsRecentes.length" tipo="bar" :labels="labelsRecentes" :datasets="dadosRecentes" :altura="260" />
      <p v-else class="py-10 text-center text-sm text-slate-500">Sem dados para exibir.</p>
    </div>

    <Alerta v-for="(aviso, i) in avisos" :key="i" tipo="aviso" titulo="Atenção" :mensagem="aviso" />
  </div>
</template>
