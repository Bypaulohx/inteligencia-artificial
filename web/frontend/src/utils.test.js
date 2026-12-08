// web/frontend/src/utils.test.js — testes puros do frontend (node:test, sem deps)
import test from 'node:test'
import assert from 'node:assert/strict'
import { num, dataBR, horaBR, mesBR, corCorrelacao, linhaDataset, CORES } from './utils.js'

test('num formata em pt-BR e trata valores ausentes', () => {
  assert.equal(num(1234.5, 1), '1.234,5')
  assert.equal(num(null), '—')
  assert.equal(num(undefined), '—')
  assert.equal(num(NaN), '—')
  assert.equal(num(0, 2), '0,00')
})

test('dataBR converte AAAA-MM-DD para DD/MM/AAAA', () => {
  assert.equal(dataBR('2019-11-30'), '30/11/2019')
  assert.equal(dataBR(null), '—')
})

test('horaBR converte ISO local para DD/MM HH:MM', () => {
  assert.equal(horaBR('2026-12-07T14:00'), '07/12 14:00')
  assert.equal(horaBR('2026-12-07T14:23:11-03:00'), '07/12 14:23')
  assert.equal(horaBR(null), '—')
})

test('mesBR usa abreviação do mês', () => {
  assert.equal(mesBR('2019-01'), 'Jan/2019')
  assert.equal(mesBR('2019-11'), 'Nov/2019')
})

test('corCorrelacao distingue sinal e intensidade', () => {
  assert.ok(corCorrelacao(1).startsWith('rgba(56, 189, 248'))
  assert.ok(corCorrelacao(-1).startsWith('rgba(248, 113, 113'))
  assert.ok(corCorrelacao(2).startsWith('rgba(56, 189, 248')) // limitado a 1
})

test('linhaDataset aplica cor e permite extras', () => {
  const ds = linhaDataset('Chuva', [1, 2], CORES[0], { yAxisID: 'y1' })
  assert.equal(ds.label, 'Chuva')
  assert.deepEqual(ds.data, [1, 2])
  assert.equal(ds.borderColor, CORES[0])
  assert.equal(ds.yAxisID, 'y1')
  assert.equal(ds.pointRadius, 0)
})
