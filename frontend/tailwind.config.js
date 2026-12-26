import forms from '@tailwindcss/forms'
import typography from '@tailwindcss/typography'

/** @type {import('tailwindcss').Config} */
export default {
  content: [
    "./index.html",
    "./src/**/*.{js,ts,jsx,tsx}",
  ],
  theme: {
    extend: {
      colors: {
        zafla: {
          navy: '#1a2332',
          gold: '#c9a84c',
          beige: '#F5F0E8',
          charcoal: '#1a1a1a',
          ivory: '#FFFFF0',
        },
      },
      fontFamily: {
        serif: ['Caladea', 'Cambria', 'Georgia', 'Noto Serif CJK SC', 'serif'],
        mono: ['Fira Code', 'Cascadia Mono', 'Consolas', 'monospace'],
      },
      animation: {
        'pulse-gold': 'pulse-gold 2s cubic-bezier(0.4, 0, 0.6, 1) infinite',
      },
      keyframes: {
        'pulse-gold': {
          '0%, 100%': { opacity: '1' },
          '50%': { opacity: '.5' },
        },
      },
    },
  },
  plugins: [forms, typography],
}
