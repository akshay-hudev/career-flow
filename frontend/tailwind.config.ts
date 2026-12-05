import type { Config } from 'tailwindcss'

// Design tokens. Neutral "ink" scale (slate) with one accent (teal).
// Text colours below were checked for WCAG AA (4.5:1) on white and on ink-50:
// ink-600 7.2:1, ink-500 4.6:1 (large/secondary text only), accent-700 5.5:1.
export default {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      colors: {
        ink: {
          50: '#f8fafc', 100: '#f1f5f9', 200: '#e2e8f0', 300: '#cbd5e1', 400: '#94a3b8',
          500: '#64748b', 600: '#475569', 700: '#334155', 800: '#1e293b', 900: '#0f172a',
        },
        accent: {
          50: '#f0fdfa', 100: '#ccfbf1', 200: '#99f6e4', 500: '#14b8a6',
          600: '#0d9488', 700: '#0f766e', 800: '#115e59', 900: '#134e4a',
        },
      },
      fontFamily: {
        sans: ['Inter', 'ui-sans-serif', 'system-ui', '-apple-system', 'Segoe UI', 'Roboto', 'sans-serif'],
      },
      maxWidth: { content: '72rem' },
      boxShadow: { card: '0 1px 2px rgb(15 23 42 / 0.04), 0 1px 3px rgb(15 23 42 / 0.06)' },
    },
  },
  plugins: [],
} satisfies Config
