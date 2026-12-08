// web/frontend/src/store.js
import { reactive } from 'vue'
import { api } from './api'

export const store = reactive({
  carregando: true,
  erro: null,
  saude: null,
  dashboard: null,
  modelos: null,
  previsao: null,
  treinamento: null,
  atualizadoEm: null,
})

export async function carregarTudo() {
  store.carregando = true
  store.erro = null
  try {
    const [saude, dashboard, modelos, previsao, treinamento] = await Promise.all([
      api.saude(),
      api.dashboard(),
      api.modelos(),
      api.previsao(),
      api.statusTreinamento(),
    ])
    store.saude = saude
    store.dashboard = dashboard
    store.modelos = modelos
    store.previsao = previsao
    store.treinamento = treinamento
    store.atualizadoEm = new Date()
  } catch (erro) {
    store.erro = erro.message
  } finally {
    store.carregando = false
  }
}

export async function atualizarAposTreinamento() {
  store.treinamento = await api.statusTreinamento()
  await carregarTudo()
}
