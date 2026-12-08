<!-- web/frontend/src/components/CartaoKPI.vue -->
<script setup>
defineProps({
  rotulo: { type: String, required: true },
  valor: { type: [String, Number], default: '—' },
  unidade: { type: String, default: '' },
  sub: { type: String, default: '' },
  icone: { type: String, default: '📊' },
  destaque: { type: Boolean, default: false },
  tom: { type: String, default: 'sky' }, // sky | violet | emerald | amber | rose
})
</script>

<template>
  <div
    class="cartao flex flex-col justify-between gap-3 transition hover:border-slate-700"
    :class="destaque ? 'ring-1 ring-sky-500/50 bg-gradient-to-br from-sky-500/10 to-slate-900/70' : ''"
  >
    <div class="flex items-start justify-between gap-3">
      <span class="rotulo leading-5">{{ rotulo }}</span>
      <span
        class="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl text-lg"
        :class="{
          'bg-sky-500/15': tom === 'sky',
          'bg-violet-500/15': tom === 'violet',
          'bg-emerald-500/15': tom === 'emerald',
          'bg-amber-500/15': tom === 'amber',
          'bg-rose-500/15': tom === 'rose',
        }"
      >{{ icone }}</span>
    </div>
    <div>
      <div class="flex items-baseline gap-1">
        <span class="text-2xl font-bold tracking-tight text-white sm:text-3xl">{{ valor }}</span>
        <span v-if="unidade" class="text-sm font-medium text-slate-400">{{ unidade }}</span>
      </div>
      <p v-if="sub" class="mt-1 text-xs text-slate-500">{{ sub }}</p>
    </div>
  </div>
</template>
