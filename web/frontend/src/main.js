// web/frontend/src/main.js
import { createApp } from 'vue'
import { Chart, registerables } from 'chart.js'
import App from './App.vue'
import './style.css'

Chart.register(...registerables)
Chart.defaults.font.family = 'Inter, ui-sans-serif, system-ui, sans-serif'
Chart.defaults.color = '#94a3b8'

createApp(App).mount('#app')
