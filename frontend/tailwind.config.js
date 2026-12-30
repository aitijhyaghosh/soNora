/** @type {import('tailwindcss').Config} */
module.exports = {
  darkMode: 'class',
  content: ["./app/**/*.{js,ts,jsx,tsx,mdx}", "./pages/**/*.{js,ts,jsx,tsx,mdx}", "./components/**/*.{js,ts,jsx,tsx,mdx}"],
  theme: {
    extend: {
      colors: {
        blush: { DEFAULT: '#fce7f3', soft: '#fdf2f8', border: '#fbcfe8' },
        canvas: '#fffafb',
        surface: '#ffffff',
        plum: '#2a1822',
        muted: '#806875',
        'muted-dim': '#a78d9b',
        accent: { DEFAULT: '#db2777', strong: '#be185d', soft: '#fce7f3' },
      },
      boxShadow: {
        card: '0 1px 2px rgba(96,30,61,.04), 0 12px 32px rgba(96,30,61,.06)',
        glow: '0 0 0 4px rgba(219,39,119,.10), 0 0 32px rgba(219,39,119,.12)',
      },
      keyframes: { 'fade-up': { '0%': { opacity: '0', transform: 'translateY(5px)' }, '100%': { opacity: '1', transform: 'translateY(0)' } } },
      animation: { 'fade-up': 'fade-up .28s ease-out both' },
    },
  },
  plugins: [],
}
