/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  darkMode: "class",
  theme: {
    extend: {
      colors: {
        navy: { 50: "#eef1fb", 100: "#d9def4", 200: "#b3bde8", 300: "#8291d4", 400: "#5566bb", 500: "#3b4b9e",
                600: "#2e3b80", 700: "#253066", 800: "#1e2a5a", 900: "#151d40", 950: "#0c1128" },
        brand: { 50: "#eef2ff", 100: "#e0e7ff", 200: "#c7d2fe", 300: "#a5b4fc", 400: "#818cf8", 500: "#6366f1",
                 600: "#4f46e5", 700: "#4338ca", 800: "#3730a3", 900: "#312e81" },
      },
      fontFamily: {
        sans: ["Inter", "ui-sans-serif", "system-ui", "-apple-system", "Segoe UI", "Roboto", "Helvetica Neue", "Arial", "sans-serif"],
        mono: ["JetBrains Mono", "ui-monospace", "SFMono-Regular", "Menlo", "monospace"],
      },
      boxShadow: {
        card: "0 1px 2px rgba(16,24,40,.04), 0 1px 3px rgba(16,24,40,.06)",
        lift: "0 10px 30px -12px rgba(30,42,90,.35)",
      },
      keyframes: {
        fadein: { "0%": { opacity: 0, transform: "translateY(4px)" }, "100%": { opacity: 1, transform: "none" } },
        pulseglow: { "0%,100%": { opacity: 1 }, "50%": { opacity: .45 } },
      },
      animation: { fadein: "fadein .25s ease-out", pulseglow: "pulseglow 1.6s ease-in-out infinite" },
    },
  },
  plugins: [],
};
