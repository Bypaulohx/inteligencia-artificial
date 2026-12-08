<!-- web/frontend/src/components/Alerta.vue -->
<script setup>
defineProps({
  tipo: { type: String, default: 'info' }, // info | aviso | erro | sucesso
  titulo: { type: String, default: '' },
  mensagem: { type: String, default: '' },
})
</script>

<template>
  <div
    class="flex gap-3 rounded-xl border px-4 py-3 text-sm"
    :class="{
      'border-sky-500/30 bg-sky-500/10 text-sky-200': tipo === 'info',
      'border-amber-500/30 bg-amber-500/10 text-amber-200': tipo === 'aviso',
      'border-rose-500/30 bg-rose-500/10 text-rose-200': tipo === 'erro',
      'border-emerald-500/30 bg-emerald-500/10 text-emerald-200': tipo === 'sucesso',
    }"
  >
    <span class="text-base leading-5">
      {{ tipo === 'erro' ? '⛔' : tipo === 'aviso' ? '⚠️' : tipo === 'sucesso' ? '✅' : 'ℹ️' }}
    </span>
    <div>
      <p v-if="titulo" class="font-semibold">{{ titulo }}</p>
      <p class="text-slate-300">{{ mensagem }}</p>
      <slot />
    </div>
  </div>
</template>
