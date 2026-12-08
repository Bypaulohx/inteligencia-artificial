// web/frontend/tailwind.config.js
export default {
  content: ['./index.html', './src/**/*.{vue,js}'],
  theme: {
    extend: {
      fontFamily: {
        sans: ['Inter', 'ui-sans-serif', 'system-ui', 'Segoe UI', 'Roboto', 'sans-serif'],
      },
      colors: {
        marca: {
          claro: '#38bdf8',
          medio: '#0284c7',
          escuro: '#0c4a6e',
        },
      },
      boxShadow: {
        cartao: '0 10px 30px -12px rgba(2, 132, 199, 0.25)',
      },
    },
  },
  plugins: [],
}
