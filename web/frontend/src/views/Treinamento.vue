<!-- web/frontend/src/views/Treinamento.vue -->
<script setup>
import { ref, computed, onMounted, onBeforeUnmount } from 'vue'
import { api } from '../api'
import { store, atualizarAposTreinamento } from '../store'
import { num } from '../utils'
import Alerta from '../components/Alerta.vue'

const status = computed(() => store.treinamento || { status: 'ocioso', mensagem: '' })
const executando = computed(() => status.value.status === 'em_execucao')
const resultados = computed(() => status.value.resultados || [])
const erroLocal = ref(null)
let temporizador = null

const seloStatus = computed(() => ({
  ocioso: { texto: 'Ocioso', classe: 'bg-slate-700 text-slate-300' },
  em_execucao: { texto: 'Em execução', classe: 'bg-sky-500/20 text-sky-200' },
  concluido: { texto: 'Concluído', classe: 'bg-emerald-500/20 text-emerald-200' },
  erro: { texto: 'Erro', classe: 'bg-rose-500/20 text-rose-200' },
}[status.value.status] || { texto: status.value.status, classe: 'bg-slate-700 text-slate-300' }))

function pararMonitor() {
  if (temporizador) { clearInterval(temporizador); temporizador = null }
}

function monitorar() {
  pararMonitor()
  temporizador = setInterval(async () => {
    try {
      const s = await api.statusTreinamento()
      store.treinamento = s
      if (s.status !== 'em_execucao') {
        pararMonitor()
        await atualizarAposTreinamento()
      }
    } catch { /* tenta novamente no próximo ciclo */ }
  }, 2000)
}

async function iniciar() {
  erroLocal.value = null
  try {
    store.treinamento = await api.iniciarTreinamento()
    monitorar()
  } catch (e) {
    erroLocal.value = e.message
    try { store.treinamento = await api.statusTreinamento() } catch { /* mantém estado */ }
  }
}

onMounted(async () => {
  try { store.treinamento = await api.statusTreinamento() } catch { /* mantém estado */ }
  if (status.value.status === 'em_execucao') monitorar()
})
onBeforeUnmount(pararMonitor)
</script>

<template>
  <div class="space-y-6">
    <div class="grid grid-cols-1 gap-6 lg:grid-cols-3">
      <div class="cartao lg:col-span-2">
        <div class="flex items-start justify-between gap-4">
          <div>
            <h2 class="text-lg font-semibold text-white">Treinamento dos modelos</h2>
            <p class="mt-1 text-sm text-slate-400">
              Executa todo o pipeline com dados reais: preparação, baselines, Regressão Linear, Dense, MLP e LSTM,
              janelas de 7 e 14 dias e avaliação final no conjunto de teste.
            </p>
          </div>
          <span class="selo shrink-0" :class="seloStatus.classe">
            <span v-if="executando" class="h-2 w-2 animate-ping rounded-full bg-sky-300"></span>
            {{ seloStatus.texto }}
          </span>
        </div>

        <p class="mt-4 text-sm text-slate-300">{{ status.mensagem }}</p>
        <div class="mt-2 grid grid-cols-2 gap-3 text-xs text-slate-500 sm:grid-cols-3">
          <div><span class="rotulo">Iniciado em</span><p class="mt-1 text-slate-300">{{ status.iniciado_em || '—' }}</p></div>
          <div><span class="rotulo">Finalizado em</span><p class="mt-1 text-slate-300">{{ status.finalizado_em || '—' }}</p></div>
          <div><span class="rotulo">Modelos avaliados</span><p class="mt-1 text-slate-300">{{ resultados.length || '—' }}</p></div>
        </div>

        <div class="mt-5 flex flex-wrap gap-3">
          <button class="botao" :disabled="executando" @click="iniciar">
            <span v-if="executando">Treinando…</span>
            <span v-else>▶ Executar treinamento</span>
          </button>
          <span v-if="executando" class="self-center text-xs text-slate-400">
            O botão fica bloqueado até a conclusão — treinamentos simultâneos são impedidos pelo backend.
          </span>
        </div>

        <Alerta v-if="status.status === 'erro'" tipo="erro" titulo="Falha no treinamento" :mensagem="status.erro || 'Erro desconhecido.'" />
        <Alerta v-if="erroLocal" tipo="erro" titulo="Não foi possível iniciar" :mensagem="erroLocal" />
      </div>

      <div class="cartao">
        <h3 class="mb-3 text-base font-semibold text-white">Metodologia</h3>
        <ul class="space-y-2 text-sm text-slate-400">
          <li>• Aquisição/limpeza e agregação horária → diária (soma da chuva, médias das demais).</li>
          <li>• Janelas de <span class="text-slate-200">7 e 14 dias</span> contíguas.</li>
          <li>• Separação <span class="text-slate-200">cronológica</span>: treino / validação / teste.</li>
          <li>• Normalização ajustada <span class="text-slate-200">apenas no treino</span> (sem vazamento).</li>
          <li>• Seleção de hiperparâmetros por RMSE de validação + <span class="text-slate-200">early stopping</span>.</li>
          <li>• Teste usado <span class="text-slate-200">somente na avaliação final</span>.</li>
          <li>• Semente fixa para reprodutibilidade.</li>
        </ul>
      </div>
    </div>

    <div class="cartao" v-if="resultados.length">
      <h2 class="mb-1 text-base font-semibold text-white">Resultado do último treinamento</h2>
      <p class="mb-4 text-xs text-slate-500">Métricas no conjunto de teste (mm)</p>
      <div class="overflow-x-auto">
        <table class="tabela">
          <thead><tr><th>Modelo</th><th>RMSE</th><th>MAE</th><th>MSE</th></tr></thead>
          <tbody>
            <tr v-for="r in resultados" :key="r.modelo">
              <td class="font-medium text-white">{{ r.rotulo || r.modelo }}</td>
              <td>{{ num(r.rmse, 2) }}</td>
              <td>{{ num(r.mae, 2) }}</td>
              <td>{{ num(r.mse, 2) }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>

    <Alerta v-else-if="status.status === 'ocioso'" tipo="info" titulo="Nenhum treinamento nesta sessão"
      mensagem="Os resultados atuais vêm dos artefatos já disponíveis. Clique em 'Executar treinamento' para retreinar os modelos com os dados reais." />
  </div>
</template>
