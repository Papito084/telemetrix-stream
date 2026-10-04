/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      colors: {
        telemetrix: {
          bg: '#0f172a',
          surface: '#1e293b',
          border: '#334155',
          muted: '#475569',
          amber: '#f59e0b',
          'amber-dim': '#b45309',
          red: '#ef4444',
          'red-dim': '#b91c1c',
          emerald: '#10b981',
          'emerald-dim': '#065f46',
          cyan: '#06b6d4',
          'cyan-dim': '#0e7490',
        },
      },
      fontFamily: {
        mono: ['"JetBrains Mono"', '"Fira Code"', 'ui-monospace', 'monospace'],
      },
      keyframes: {
        'pulse-amber': {
          '0%, 100%': { opacity: '1', boxShadow: '0 0 0 0 rgba(245,158,11,0.4)' },
          '50%': { opacity: '0.8', boxShadow: '0 0 0 6px rgba(245,158,11,0)' },
        },
        'glow-red': {
          '0%, 100%': { boxShadow: '0 0 4px rgba(239,68,68,0.3)' },
          '50%': { boxShadow: '0 0 16px rgba(239,68,68,0.8)' },
        },
        'slide-in': {
          '0%': { transform: 'translateY(-12px)', opacity: '0' },
          '100%': { transform: 'translateY(0)', opacity: '1' },
        },
        'pulse-dot': {
          '0%, 100%': { opacity: '1' },
          '50%': { opacity: '0.3' },
        },
      },
      animation: {
        'pulse-amber': 'pulse-amber 2s ease-in-out infinite',
        'glow-red': 'glow-red 1.5s ease-in-out infinite',
        'slide-in': 'slide-in 0.25s ease-out forwards',
        'pulse-dot': 'pulse-dot 1.4s ease-in-out infinite',
      },
    },
  },
  plugins: [],
};
