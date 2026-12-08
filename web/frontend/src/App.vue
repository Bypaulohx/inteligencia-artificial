<!-- web/frontend/src/App.vue -->
<script setup>
import { ref, computed, onMounted } from 'vue'
import { store, carregarTudo } from './store'
import Dashboard from './views/Dashboard.vue'
import Historico from './views/Historico.vue'
import PrevisaoView from './views/PrevisaoView.vue'
import Comparacao from './views/Comparacao.vue'
import Treinamento from './views/Treinamento.vue'

const abas = [
  { id: 'dashboard', rotulo: 'Dashboard', icone: '📊', titulo: 'Visão geral', descricao: 'Indicadores e previsão do próximo dia' },
  { id: 'historico', rotulo: 'Análise histórica', icone: '📈', titulo: 'Análise histórica', descricao: 'Séries, temperatura, umidade e correlação' },
  { id: 'previsao', rotulo: 'Previsão', icone: '🔮', titulo: 'Previsão', descricao: 'Estimativa e comparação observado × previsto' },
  { id: 'comparacao', rotulo: 'Comparação', icone: '⚖️', titulo: 'Comparação dos modelos', descricao: 'Métricas de todos os modelos' },
  { id: 'treinamento', rotulo: 'Treinamento', icone: '🧠', titulo: 'Treinamento', descricao: 'Execução controlada do pipeline' },
]
const componentes = {
  dashboard: Dashboard, historico: Historico, previsao: PrevisaoView,
  comparacao: Comparacao, treinamento: Treinamento,
}
const aba = ref('dashboard')
const componenteAtual = computed(() => componentes[aba.value])
const abaAtual = computed(() => abas.find((a) => a.id === aba.value) || abas[0])
const carregandoInicial = computed(() => store.carregando && !store.dashboard && !store.erro)
const falhaInicial = computed(() => !!store.erro && !store.dashboard)

function atualizar() { carregarTudo() }
onMounted(carregarTudo)
</script>

<template>
  <div class="min-h-screen lg:flex">
    <!-- Sidebar (desktop) -->
    <aside class="hidden w-64 shrink-0 flex-col border-r border-slate-800/80 bg-slate-950/60 lg:flex">
      <div class="flex items-center gap-3 px-6 py-6">
        <div class="flex h-11 w-11 items-center justify-center rounded-2xl bg-gradient-to-br from-sky-400 to-indigo-600 text-xl shadow-lg">🌦️</div>
        <div>
          <p class="text-lg font-bold leading-tight text-white">Pluvia <span class="text-sky-400">IA</span></p>
          <p class="text-[11px] text-slate-500">Previsão de chuva · Palmas/TO</p>
        </div>
      </div>
      <nav class="flex-1 space-y-1 px-3">
        <button v-for="item in abas" :key="item.id" @click="aba = item.id"
          class="flex w-full items-center gap-3 rounded-xl px-3 py-2.5 text-sm font-medium transition"
          :class="aba === item.id
            ? 'bg-sky-500/15 text-sky-300 ring-1 ring-sky-500/30'
            : 'text-slate-400 hover:bg-slate-800/60 hover:text-slate-200'">
          <span class="text-base">{{ item.icone }}</span>{{ item.rotulo }}
        </button>
      </nav>
      <div class="border-t border-slate-800/80 px-6 py-4 text-[11px] leading-5 text-slate-600">
        <p class="font-semibold text-slate-500">Fonte de dados</p>
        <p>INMET · Estação A009 (Palmas/TO)</p>
        <p class="mt-2">Séries temporais + redes neurais</p>
      </div>
    </aside>

    <!-- Conteúdo -->
    <div class="min-w-0 flex-1">
      <!-- Cabeçalho -->
      <header class="sticky top-0 z-20 flex flex-wrap items-center justify-between gap-3 border-b border-slate-800/70 bg-slate-950/80 px-5 py-4 backdrop-blur lg:px-8">
        <div>
          <h1 class="text-lg font-bold text-white sm:text-xl">{{ abaAtual.titulo }}</h1>
          <p class="text-xs text-slate-500">{{ abaAtual.descricao }}</p>
        </div>
        <div class="flex items-center gap-2">
          <span class="selo hidden bg-emerald-500/10 text-emerald-300 sm:inline-flex">● Dados reais INMET</span>
          <span class="selo hidden md:inline-flex" :class="store.saude?.modelos_treinados ? 'bg-sky-500/10 text-sky-300' : 'bg-amber-500/10 text-amber-300'">
            {{ store.saude?.modelos_treinados ? 'Modelos treinados' : 'Só baselines' }}
          </span>
          <button class="botao-suave" :disabled="store.carregando" @click="atualizar">
            <span :class="store.carregando ? 'animate-spin' : ''">⟳</span> Atualizar
          </button>
        </div>
      </header>

      <!-- Navegação mobile -->
      <nav class="flex gap-2 overflow-x-auto border-b border-slate-800/70 px-4 py-2 lg:hidden">
        <button v-for="item in abas" :key="item.id" @click="aba = item.id"
          class="whitespace-nowrap rounded-lg px-3 py-1.5 text-xs font-medium"
          :class="aba === item.id ? 'bg-sky-500/20 text-sky-300' : 'bg-slate-800/60 text-slate-400'">
          {{ item.icone }} {{ item.rotulo }}
        </button>
      </nav>

      <main class="px-4 py-6 lg:px-8 lg:py-8">
        <!-- Carregando -->
        <div v-if="carregandoInicial" class="flex flex-col items-center justify-center gap-3 py-24 text-slate-400">
          <div class="h-10 w-10 animate-spin rounded-full border-2 border-slate-700 border-t-sky-400"></div>
          <p class="text-sm">Carregando dados e métricas reais…</p>
        </div>

        <!-- Falha de conexão -->
        <div v-else-if="falhaInicial" class="mx-auto max-w-lg">
          <div class="cartao text-center">
            <p class="text-4xl">🔌</p>
            <h2 class="mt-3 text-lg font-semibold text-white">Backend indisponível</h2>
            <p class="mt-2 text-sm text-slate-400">{{ store.erro }}</p>
            <p class="mt-2 text-xs text-slate-500">Inicie a API: <code class="rounded bg-slate-800 px-1 py-0.5">uvicorn web.backend.app:app --reload --port 8000</code></p>
            <button class="botao mt-5" @click="atualizar">Tentar novamente</button>
          </div>
        </div>

        <!-- Conteúdo -->
        <template v-else>
          <div v-if="store.erro" class="mb-5 rounded-xl border border-amber-500/30 bg-amber-500/10 px-4 py-3 text-sm text-amber-200">
            ⚠️ {{ store.erro }}
          </div>
          <component :is="componenteAtual" />
        </template>
      </main>

      <footer class="border-t border-slate-800/70 px-5 py-5 text-[11px] leading-5 text-slate-600 lg:px-8">
        <p>
          Metodologia: Augusto Carvalho Soares (2022), <em>Análise de Séries Temporais com uso de Redes Neurais
          Artificiais em dados Meteorológicos para Previsão de Chuva e Eventos Climáticos Severos</em>; e relatório
          <em>Previsão da Precipitação Diária em Palmas-TO com Redes Neurais Artificiais</em>.
        </p>
        <p class="mt-1">Todos os valores exibidos derivam de observações reais do INMET e de modelos efetivamente treinados. Nenhum dado é simulado.</p>
      </footer>
    </div>
  </div>
</template>
