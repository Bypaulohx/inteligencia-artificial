// web/frontend/src/api.test.js — cliente HTTP do frontend com fetch simulado
import test from 'node:test'
import assert from 'node:assert/strict'

globalThis.window = { location: { origin: 'http://localhost:5173' } }

const { api } = await import('./api.js')

function simular(handler) {
  globalThis.fetch = async (url, options = {}) => {
    const r = await handler(String(url), options)
    return {
      ok: r.status >= 200 && r.status < 300,
      status: r.status,
      json: async () => r.body ?? {},
    }
  }
}

test('saude monta a URL /api/saude e retorna o corpo', async () => {
  let vista
  simular((url) => { vista = url; return { status: 200, body: { status: 'ok' } } })
  const corpo = await api.saude()
  assert.ok(vista.includes('/api/saude'))
  assert.equal(corpo.status, 'ok')
})

test('parâmetros são serializados e vazios são ignorados', async () => {
  let vista
  simular((url) => { vista = url; return { status: 200, body: {} } })
  await api.tempoReal({ lat: -10.2491, lon: -48.3243, cidade: '', forcar: null })
  const u = new URL(vista)
  assert.equal(u.searchParams.get('lat'), '-10.2491')
  assert.equal(u.searchParams.get('lon'), '-48.3243')
  assert.equal(u.searchParams.has('cidade'), false)
  assert.equal(u.searchParams.has('forcar'), false)
})

test('atualizarTempoReal usa POST', async () => {
  let metodo
  simular((_url, opts) => { metodo = opts.method; return { status: 200, body: { em_cache: false } } })
  const corpo = await api.atualizarTempoReal({ lat: -10.2, lon: -48.3 })
  assert.equal(metodo, 'POST')
  assert.equal(corpo.em_cache, false)
})

test('erro com campo "erro" vira mensagem legível', async () => {
  simular(() => ({ status: 503, body: { erro: 'Serviço indisponível' } }))
  await assert.rejects(() => api.tempoReal(), /Serviço indisponível/)
})

test('erro de validação 422 com array detail é concatenado', async () => {
  simular(() => ({ status: 422, body: { detail: [{ msg: 'lat inválida' }, { msg: 'lon inválida' }] } }))
  await assert.rejects(() => api.tempoReal(), /lat inválida; lon inválida/)
})

test('falha de rede vira mensagem amigável (sem detalhes internos)', async () => {
  globalThis.fetch = async () => { throw new TypeError('ECONNREFUSED 127.0.0.1:8000') }
  await assert.rejects(() => api.saude(), /backend/)
})

test('novos endpoints Open-Meteo estão disponíveis no cliente', async () => {
  simular((url) => ({ status: 200, body: { rota: url } }))
  for (const [nome, chamada] of [
    ['localidades', () => api.localidades({ nome: 'Palmas' })],
    ['compatibilidade', () => api.compatibilidade()],
    ['previsoesOrigens', () => api.previsoesOrigens()],
    ['estadoTempoReal', () => api.estadoTempoReal()],
  ]) {
    const corpo = await chamada()
    assert.ok(corpo.rota.includes('/api/'), nome)
  }
})

test('endpoints antigos continuam no cliente', () => {
  for (const nome of ['saude', 'dashboard', 'historico', 'modelos', 'previsao', 'statusTreinamento', 'iniciarTreinamento']) {
    assert.equal(typeof api[nome], 'function', nome)
  }
})
