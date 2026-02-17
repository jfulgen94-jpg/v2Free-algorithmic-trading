/** @type {import('tailwindcss').Config} */
export default {
  content: ['./src/renderer/src/**/*.{js,ts,jsx,tsx}', './src/renderer/index.html'],
  darkMode: 'class',
  theme: {
    extend: {
      colors: {
        // Professional dark trading theme
        surface: {
          DEFAULT: '#0f1419',
          50: '#1a2332',
          100: '#151c27',
          200: '#121920',
          300: '#0f1419',
          400: '#0b0f14',
          500: '#080b10',
        },
        border: {
          DEFAULT: 'rgba(255, 255, 255, 0.08)',
          hover: 'rgba(255, 255, 255, 0.15)',
        },
        // Semantic colors
        bullish: '#00ff41',
        bearish: '#ff3b30',
        info: '#1e90ff',
        warning: '#ffaa00',
        accent: '#6366f1',
        muted: '#6b7280',
      },
      fontFamily: {
        mono: ['JetBrains Mono', 'SF Mono', 'Roboto Mono', 'Fira Code', 'monospace'],
        sans: ['Inter', 'SF Pro Display', 'system-ui', 'sans-serif'],
      },
      animation: {
        'pulse-green': 'pulse-green 1.5s ease-in-out',
        'pulse-red': 'pulse-red 1.5s ease-in-out',
        'slide-in': 'slide-in 0.2s ease-out',
        'fade-in': 'fade-in 0.15s ease-out',
      },
      keyframes: {
        'pulse-green': {
          '0%, 100%': { backgroundColor: 'transparent' },
          '50%': { backgroundColor: 'rgba(0, 255, 65, 0.15)' },
        },
        'pulse-red': {
          '0%, 100%': { backgroundColor: 'transparent' },
          '50%': { backgroundColor: 'rgba(255, 59, 48, 0.15)' },
        },
        'slide-in': {
          '0%': { transform: 'translateX(-10px)', opacity: '0' },
          '100%': { transform: 'translateX(0)', opacity: '1' },
        },
        'fade-in': {
          '0%': { opacity: '0' },
          '100%': { opacity: '1' },
        },
      },
    },
  },
  plugins: [],
}
