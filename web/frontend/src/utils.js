// web/frontend/src/utils.js
export function num(valor, casas = 1) {
  if (valor === null || valor === undefined || Number.isNaN(valor)) return '—'
  return Number(valor).toLocaleString('pt-BR', {
    minimumFractionDigits: casas,
    maximumFractionDigits: casas,
  })
}

export function dataBR(iso) {
  if (!iso) return '—'
  const partes = String(iso).slice(0, 10).split('-')
  if (partes.length !== 3) return iso
  return `${partes[2]}/${partes[1]}/${partes[0]}`
}

export function horaBR(iso) {
  if (!iso) return '—'
  const [data, hora = ''] = String(iso).split('T')
  const partes = data.split('-')
  if (partes.length !== 3) return iso
  return `${partes[2]}/${partes[1]} ${hora.slice(0, 5)}`
}

export function mesBR(anoMes) {
  if (!anoMes) return '—'
  const [ano, mes] = anoMes.split('-')
  const nomes = ['Jan', 'Fev', 'Mar', 'Abr', 'Mai', 'Jun', 'Jul', 'Ago', 'Set', 'Out', 'Nov', 'Dez']
  return `${nomes[Number(mes) - 1] || mes}/${ano}`
}

export function corCorrelacao(valor) {
  const v = Math.max(-1, Math.min(1, Number(valor) || 0))
  const intensidade = Math.abs(v)
  const alfa = 0.12 + intensidade * 0.72
  return v >= 0
    ? `rgba(56, 189, 248, ${alfa.toFixed(2)})`   // azul: correlação positiva
    : `rgba(248, 113, 113, ${alfa.toFixed(2)})`  // vermelho: correlação negativa
}

export const CORES = [
  '#38bdf8', '#818cf8', '#34d399', '#fbbf24', '#fb7185', '#a78bfa', '#22d3ee', '#f472b6',
]

export function linhaDataset(rotulo, dados, cor, extras = {}) {
  return {
    label: rotulo,
    data: dados,
    borderColor: cor,
    backgroundColor: cor + '33',
    pointRadius: 0,
    borderWidth: 2,
    tension: 0.25,
    fill: false,
    ...extras,
  }
}
