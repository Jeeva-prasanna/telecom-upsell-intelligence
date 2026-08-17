/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,jsx}'],
  theme: {
    extend: {
      colors: {
        // Enterprise navy sidebar + blue primary action colour.
        navy: {
          700: '#1e293b', 800: '#172033', 900: '#0f172a', 950: '#0b1220',
        },
        brand: {
          50: '#eff6ff', 100: '#cde2fb', 200: '#9ec5f4', 300: '#6da7ec',
          400: '#3987e5', 500: '#2a78d6', 600: '#256abf', 700: '#1c5cab',
          800: '#184f95', 900: '#104281',
        },
      },
      fontFamily: {
        sans: ['Inter', 'ui-sans-serif', 'system-ui', '-apple-system', 'Segoe UI', 'Roboto', 'sans-serif'],
      },
      boxShadow: { card: '0 1px 2px 0 rgb(15 23 42 / 0.04), 0 1px 3px 0 rgb(15 23 42 / 0.06)' },
    },
  },
  plugins: [],
}
