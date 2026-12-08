// web/frontend/src/api.js
const BASE = '/api'

async function requisitar(caminho, { params = {}, method = 'GET' } = {}) {
  const url = new URL(BASE + caminho, window.location.origin)
  Object.entries(params).forEach(([chave, valor]) => {
    if (valor !== null && valor !== undefined && valor !== '') url.searchParams.set(chave, valor)
  })

  let resposta
  try {
    resposta = await fetch(url, { method })
  } catch (erro) {
    throw new Error(
      'Não foi possível conectar ao backend. Verifique se a API está em execução na porta 8000.'
    )
  }

  let dados = {}
  try { dados = await resposta.json() } catch { /* corpo vazio */ }

  if (!resposta.ok) {
    let mensagem = dados.erro || dados.detail || `Erro HTTP ${resposta.status}`
    if (Array.isArray(mensagem)) mensagem = mensagem.map((item) => item.msg || String(item)).join('; ')
    throw new Error(mensagem)
  }
  return dados
}

export const api = {
  saude: () => requisitar('/saude'),
  dashboard: (params) => requisitar('/dashboard', { params }),
  historico: (params) => requisitar('/historico', { params }),
  modelos: () => requisitar('/modelos'),
  previsao: () => requisitar('/previsao'),
  statusTreinamento: () => requisitar('/treinamento'),
  iniciarTreinamento: () => requisitar('/treinamento', { method: 'POST' }),
  // Integração Open-Meteo (tempo real)
  tempoReal: (params) => requisitar('/tempo-real', { params }),
  atualizarTempoReal: (params) => requisitar('/tempo-real/atualizar', { params, method: 'POST' }),
  localidades: (params) => requisitar('/tempo-real/localidades', { params }),
  estadoTempoReal: () => requisitar('/tempo-real/estado'),
  compatibilidade: () => requisitar('/tempo-real/compatibilidade'),
  previsoesOrigens: (params = {}) => requisitar('/previsoes-origens', { params }),
}
