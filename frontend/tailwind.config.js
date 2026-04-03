/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{js,ts,jsx,tsx}"],
  theme: {
    extend: {
      fontFamily: {
        sans: ["DM Sans", "system-ui", "sans-serif"],
      },
      colors: {
        surface: {
          DEFAULT: "#0f1419",
          card: "#1a222c",
          muted: "#243040",
        },
        accent: {
          DEFAULT: "#3b82f6",
          hover: "#2563eb",
        },
        ink: {
          DEFAULT: "#e7edf4",
          muted: "#8b9cb0",
        },
      },
    },
  },
  plugins: [],
};
