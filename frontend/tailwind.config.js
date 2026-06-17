/** @type {import('tailwindcss').Config} */
module.exports = {
  content: [
    "./app/**/*.{js,ts,jsx,tsx}",
    "./components/**/*.{js,ts,jsx,tsx}"
  ],
  darkMode: 'class',
  theme: {
    extend: {
      colors: {
        background: "#09090b", // Vercel/Linear dark background
        foreground: "#fafafa",
        card: "#18181b",
        border: "#27272a",
        accent: "#3f3f46",
        primary: {
          DEFAULT: "#ffffff",
          foreground: "#09090b"
        },
        success: "#10b981", // Crisp clean emerald indicators
        warning: "#f59e0b",
        danger: "#ef4444"
      },
      fontFamily: {
        sans: ["Inter", "sans-serif"]
      }
    }
  },
  plugins: []
}
