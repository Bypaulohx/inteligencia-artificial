<!-- web/frontend/src/components/PainelTempoReal.vue -->
<script setup>
import { ref, computed, onMounted } from 'vue'
import { api } from '../api'
import { num, dataBR, horaBR, CORES, linhaDataset } from '../utils'
import CartaoKPI from './CartaoKPI.vue'
import Grafico from './Grafico.vue'
import Alerta from './Alerta.vue'

const PALMAS = { nome: 'Palmas, TO', latitude: -10.2491, longitude: -48.3243 }

const envelope = ref(null)
const origens = ref(null)
const compat = ref(null)
const carregando = ref(false)
const erro = ref(null)
const busca = ref('')
const resultados = ref([])
const buscando = ref(false)
const mostrarCoords = ref(false)
const lat = ref(PALMAS.latitude)
const lon = ref(PALMAS.longitude)
const localidadeNome = ref(PALMAS.nome)

const dados = computed(() => envelope.value?.dados || null)
const atual = computed(() => dados.value?.atual || null)
const horaria = computed(() => dados.value?.horaria || [])
const diaria = computed(() => dados.value?.diaria || [])
const indisponivel = computed(() => !!envelope.value && !envelope.value.disponivel)
const desatualizado = computed(() => !!envelope.value?.desatualizado)
const temDados = computed(() => !!atual.value)

const fontes = computed(() => {
  const mapa = {}
  for (const f of (origens.value?.fontes || [])) mapa[f.id] = f
  return mapa
})
const motivos = computed(() => compat.value?.conclusao?.motivos || origens.value?.compatibilidade?.motivos || [])

async function carregar(forcar = false) {
  carregando.value = true
  erro.value = null
  try {
    const params = { lat: lat.value, lon: lon.value }
    const resposta = forcar
      ? await api.atualizarTempoReal(params)
      : await api.tempoReal(params)
    envelope.value = resposta
    if (!resposta.disponivel) erro.value = resposta.aviso || 'Serviço meteorológico indisponível.'
  } catch (e) {
    erro.value = e.message
    envelope.value = null
  } finally {
    carregando.value = false
  }
}

async function carregarOrigens() {
  try {
    // Envia a localidade selecionada para que origens e auditoria sejam
    // calculadas para a MESMA cidade exibida no painel de condicoes.
    origens.value = await api.previsoesOrigens({ lat: lat.value, lon: lon.value })
  } catch { origens.value = null }
  carregarCompat()
}
function carregarCompat() {
  // /api/previsoes-origens ja traz a conclusao da auditoria calculada com os
  // dados da localidade solicitada. Nao usamos /api/tempo-real/compatibilidade,
  // que le o cache global e poderia exibir resultados de outra cidade.
  compat.value = origens.value?.compatibilidade
    ? { conclusao: origens.value.compatibilidade }
    : null
}

function atualizar() {
  carregar(true)
  carregarOrigens()  // recarrega origens E compatibilidade da localidade atual
}

async function buscarCidades() {
  if (busca.value.trim().length < 2) return
  buscando.value = true
  try {
    const r = await api.localidades({ nome: busca.value.trim() })
    resultados.value = r.resultados || []
  } catch { resultados.value = [] }
  finally { buscando.value = false }
}

function usarCidade(c) {
  lat.value = c.latitude
  lon.value = c.longitude
  localidadeNome.value = [c.nome, c.regiao || c.pais].filter(Boolean).join(', ')
  resultados.value = []
  busca.value = ''
  atualizar()
}

function aplicarCoordenadas() {
  const la = Number(lat.value), lo = Number(lon.value)
  if (!Number.isFinite(la) || !Number.isFinite(lo) || la < -90 || la > 90 || lo < -180 || lo > 180) {
    erro.value = 'Coordenadas inválidas. Latitude entre -90 e 90; longitude entre -180 e 180.'
    return
  }
  localidadeNome.value = `(${la.toFixed(3)}, ${lo.toFixed(3)})`
  mostrarCoords.value = false
  atualizar()
}

function voltarPalmas() {
  lat.value = PALMAS.latitude
  lon.value = PALMAS.longitude
  localidadeNome.value = PALMAS.nome
  resultados.value = []
  atualizar()
}

onMounted(() => {
  carregar()
  carregarOrigens()  // também atualiza a compatibilidade da localidade atual
})

// ---- gráficos -------------------------------------------------------------
const opcoesHorario = {
  scales: {
    y: { position: 'left', min: 0, max: 100, title: { display: true, text: 'Probabilidade (%)', color: '#94a3b8' } },
    y1: { position: 'right', beginAtZero: true, title: { display: true, text: 'Precipitação (mm)', color: '#94a3b8' }, grid: { drawOnChartArea: false } },
  },
}
const labelsHorario = computed(() => horaria.value.map((h) => horaBR(h.horario)))
const dsHorario = computed(() => [
  {
    type: 'line', label: 'Probabilidade de chuva (%)',
    data: horaria.value.map((h) => h.probabilidade_chuva_pct),
    borderColor: CORES[3], backgroundColor: 'rgba(251,191,36,0.12)',
    yAxisID: 'y', pointRadius: 0, borderWidth: 2, tension: 0.3, fill: true,
  },
  {
    type: 'bar', label: 'Precipitação (mm)',
    data: horaria.value.map((h) => h.precipitacao_mm),
    backgroundColor: 'rgba(56, 189, 248, 0.7)', yAxisID: 'y1', borderRadius: 2,
  },
])

const opcoesDiario = {
  scales: {
    y: { position: 'left', beginAtZero: true, title: { display: true, text: 'Precipitação (mm)', color: '#94a3b8' } },
    y1: { position: 'right', min: 0, max: 100, title: { display: true, text: 'Probabilidade (%)', color: '#94a3b8' }, grid: { drawOnChartArea: false } },
  },
}
const labelsDiario = computed(() => diaria.value.map((d) => dataBR(d.data)))
const dsDiario = computed(() => [
  {
    type: 'bar', label: 'Precipitação prevista (mm)',
    data: diaria.value.map((d) => d.precipitacao_mm),
    backgroundColor: 'rgba(56, 189, 248, 0.72)', yAxisID: 'y', borderRadius: 4,
  },
  linhaDataset('Probabilidade máx. (%)', diaria.value.map((d) => d.probabilidade_chuva_pct), CORES[3], { yAxisID: 'y1', type: 'line' }),
])
</script>

<template>
  <section class="space-y-5">
    <!-- Cabeçalho + controles -->
    <div class="flex flex-wrap items-center justify-between gap-3">
      <div>
        <h2 class="text-base font-semibold text-white">🌤️ Condições atuais e previsão · Open-Meteo</h2>
        <p class="text-xs text-slate-500">
          Fonte externa de previsão numérica, distinta dos modelos de IA local e dos dados históricos do INMET
        </p>
      </div>
      <div class="flex flex-wrap items-center gap-2">
        <span class="selo bg-sky-500/10 text-sky-300">{{ localidadeNome }}</span>
        <span v-if="envelope?.ultima_atualizacao" class="text-xs text-slate-500">
          Atualizado em {{ horaBR(envelope.ultima_atualizacao) }} (America/Sao_Paulo)
        </span>
        <button class="botao" :disabled="carregando" @click="atualizar">
          <span :class="carregando ? 'animate-spin' : ''">⟳</span>
          {{ carregando ? 'Atualizando…' : 'Atualizar dados' }}
        </button>
      </div>
    </div>

    <!-- Seletor de localidade -->
    <div class="cartao">
      <div class="flex flex-wrap items-end gap-3">
        <div class="min-w-[200px] flex-1">
          <label class="rotulo mb-1 block">Buscar cidade</label>
          <div class="flex gap-2">
            <input v-model="busca" class="campo flex-1" placeholder="Ex.: Palmas, São Paulo…"
              @keyup.enter="buscarCidades" />
            <button class="botao-suave" :disabled="buscando" @click="buscarCidades">
              {{ buscando ? '…' : 'Buscar' }}
            </button>
          </div>
        </div>
        <button class="botao-suave" @click="mostrarCoords = !mostrarCoords">Usar coordenadas</button>
        <button class="botao-suave" @click="voltarPalmas">Palmas-TO (padrão)</button>
      </div>

      <div v-if="resultados.length" class="mt-3 flex flex-wrap gap-2">
        <button v-for="(c, i) in resultados" :key="i" class="botao-suave text-xs" @click="usarCidade(c)">
          📍 {{ c.nome }}<span v-if="c.regiao">, {{ c.regiao }}</span><span v-if="c.pais"> · {{ c.pais }}</span>
        </button>
      </div>

      <div v-if="mostrarCoords" class="mt-3 flex flex-wrap items-end gap-3 border-t border-slate-800 pt-3">
        <div><label class="rotulo mb-1 block">Latitude</label><input v-model.number="lat" type="number" step="0.0001" class="campo w-32" /></div>
        <div><label class="rotulo mb-1 block">Longitude</label><input v-model.number="lon" type="number" step="0.0001" class="campo w-32" /></div>
        <button class="botao" @click="aplicarCoordenadas">Aplicar</button>
      </div>
    </div>

    <!-- Estados -->
    <div v-if="carregando && !temDados" class="cartao flex items-center justify-center gap-3 py-12 text-slate-400">
      <div class="h-8 w-8 animate-spin rounded-full border-2 border-slate-700 border-t-sky-400"></div>
      <span class="text-sm">Consultando a Open-Meteo…</span>
    </div>
    <!-- Erro de rede/falha de requisicao. Quando a API responde "indisponivel",
         apenas o alerta de indisponibilidade e exibido (evita mensagem duplicada). -->
    <Alerta v-if="erro && !carregando && !indisponivel" tipo="erro" titulo="Não foi possível carregar" :mensagem="erro" />
    <Alerta v-if="indisponivel && !carregando" tipo="aviso" titulo="API meteorológica indisponível"
      :mensagem="envelope?.aviso || 'Tente novamente mais tarde.'" />
    <Alerta v-if="desatualizado && !indisponivel" tipo="aviso" titulo="Dados em cache"
      :mensagem="envelope?.aviso || 'Exibindo a última leitura obtida.'" />

    <!-- Condições atuais -->
    <template v-if="temDados">
      <div class="grid grid-cols-2 gap-4 md:grid-cols-3 xl:grid-cols-6">
        <CartaoKPI rotulo="Temperatura atual" :valor="num(atual.temperatura_c, 1)" unidade="°C" icone="🌡️" tom="amber" />
        <CartaoKPI rotulo="Umidade relativa" :valor="num(atual.umidade_pct, 0)" unidade="%" icone="💧" tom="sky" />
        <CartaoKPI rotulo="Pressão atmosférica" :valor="num(atual.pressao_mb, 1)" unidade="hPa" icone="📈" tom="violet" />
        <CartaoKPI rotulo="Velocidade do vento" :valor="num(atual.vento_ms, 1)" unidade="m/s" icone="🌬️" tom="emerald" />
        <CartaoKPI rotulo="Precipitação atual" :valor="num(atual.precipitacao_mm, 1)" unidade="mm" icone="🌧️" tom="sky" />
        <CartaoKPI rotulo="Probabilidade de chuva" :valor="num(atual.probabilidade_chuva_pct, 0)" unidade="%" icone="☔" tom="rose" destaque />
      </div>

      <div class="grid grid-cols-1 gap-6 xl:grid-cols-2">
        <div class="cartao">
          <h3 class="mb-1 text-base font-semibold text-white">Previsão horária (próximas 48 h)</h3>
          <p class="mb-4 text-xs text-slate-500">Probabilidade de chuva (%) e precipitação prevista (mm)</p>
          <Grafico v-if="labelsHorario.length" tipo="bar" :labels="labelsHorario" :datasets="dsHorario"
            :opcoes="opcoesHorario" :altura="270" />
          <p v-else class="py-10 text-center text-sm text-slate-500">Sem previsão horária.</p>
        </div>
        <div class="cartao">
          <h3 class="mb-1 text-base font-semibold text-white">Precipitação diária prevista</h3>
          <p class="mb-4 text-xs text-slate-500">Hoje e próximos 7 dias · fonte Open-Meteo</p>
          <Grafico v-if="labelsDiario.length" tipo="bar" :labels="labelsDiario" :datasets="dsDiario"
            :opcoes="opcoesDiario" :altura="270" />
          <p v-else class="py-10 text-center text-sm text-slate-500">Sem previsão diária.</p>
        </div>
      </div>

      <div class="cartao">
        <h3 class="mb-1 text-base font-semibold text-white">Precipitação prevista — hoje e próximos 7 dias</h3>
        <p class="mb-4 text-xs text-slate-500">Valores fornecidos pela Open-Meteo (não produzidos pela IA local)</p>
        <div class="overflow-x-auto">
          <table class="tabela">
            <thead><tr><th>Data</th><th>Precipitação</th><th>Probab. máx. de chuva</th><th>Temp. máx.</th><th>Temp. mín.</th></tr></thead>
            <tbody>
              <tr v-for="(d, i) in diaria" :key="d.data">
                <td class="whitespace-nowrap font-medium text-white">
                  {{ dataBR(d.data) }}
                  <span v-if="i === 0" class="ml-2 selo bg-sky-500/15 text-sky-200">hoje</span>
                </td>
                <td>{{ num(d.precipitacao_mm, 1) }} mm</td>
                <td>{{ num(d.probabilidade_chuva_pct, 0) }} %</td>
                <td>{{ num(d.temperatura_max_c, 1) }} °C</td>
                <td>{{ num(d.temperatura_min_c, 1) }} °C</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </template>

    <!-- Origens separadas (ponto fundamental) -->
    <div class="cartao ring-1 ring-sky-500/20">
      <h3 class="text-base font-semibold text-white">Origens das previsões — mantidas separadas</h3>
      <p class="mt-1 text-xs text-slate-500">
        {{ origens?.aviso || 'As previsões têm origens distintas e não são combinadas.' }}
      </p>

      <div class="mt-4 grid grid-cols-1 gap-4 md:grid-cols-2">
        <div class="rounded-xl border border-slate-800 bg-slate-950/40 p-4">
          <span class="selo bg-amber-500/15 text-amber-200">1 · Open-Meteo (API externa)</span>
          <p class="mt-3 text-2xl font-bold text-white">
            {{ fontes.open_meteo?.previsao_amanha_mm !== null && fontes.open_meteo?.previsao_amanha_mm !== undefined ? num(fontes.open_meteo.previsao_amanha_mm, 1) + ' mm' : '—' }}
          </p>
          <p class="text-xs text-slate-500">Precipitação prevista para {{ dataBR(fontes.open_meteo?.data_amanha) }}</p>
          <p class="mt-3 text-xs leading-5 text-slate-400">
            Previsão numérica externa. <strong class="text-amber-200">Não foi produzida pela IA local.</strong>
            Probabilidade: {{ num(fontes.open_meteo?.probabilidade_amanha_pct, 0) }} %.
          </p>
        </div>
        <div class="rounded-xl border border-slate-800 bg-slate-950/40 p-4">
          <span class="selo bg-emerald-500/15 text-emerald-200">2 · IA local (modelos INMET)</span>
          <p class="mt-3 text-2xl font-bold text-white">
            {{ fontes.ia_local?.estimativa_mm !== null && fontes.ia_local?.estimativa_mm !== undefined ? num(fontes.ia_local.estimativa_mm, 1) + ' mm' : '—' }}
          </p>
          <p class="text-xs text-slate-500">Previsto para {{ dataBR(fontes.ia_local?.data_prevista) }} · {{ fontes.ia_local?.melhor_modelo_rotulo }}</p>
          <p class="mt-3 text-xs leading-5 text-slate-400">
            Modelos treinados com observações reais do INMET (última observação
            {{ dataBR(fontes.ia_local?.ultima_observacao) }}). <strong class="text-emerald-200">Não usa dados da Open-Meteo.</strong>
          </p>
        </div>
      </div>

      <details class="mt-4 rounded-xl border border-slate-800 bg-slate-950/30 p-3">
        <summary class="cursor-pointer text-sm font-medium text-sky-300">
          Por que não alimentamos a IA local com os dados recentes?
        </summary>
        <p class="mt-2 text-xs leading-5 text-slate-400">
          Veredito: <span class="font-semibold text-white">{{ compat?.conclusao?.veredito || origens?.compatibilidade?.veredito || 'manter_separadas' }}</span>
          · estruturalmente compatível: {{ compat?.conclusao?.estruturalmente_compativel ?? '—' }}
          · estatisticamente compatível: {{ compat?.conclusao?.estatisticamente_compativel ?? '—' }}.
          Nenhuma previsão futura é usada como entrada do modelo local (sem vazamento de dados).
        </p>
        <ul class="mt-2 list-disc space-y-1 pl-5 text-xs text-slate-400">
          <li v-for="(motivo, i) in motivos" :key="i">{{ motivo }}</li>
        </ul>
      </details>
    </div>
  </section>
</template>
