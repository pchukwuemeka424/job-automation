import type { Config } from "tailwindcss";

const config: Config = {
  content: [
    "./src/pages/**/*.{js,ts,jsx,tsx,mdx}",
    "./src/components/**/*.{js,ts,jsx,tsx,mdx}",
    "./src/app/**/*.{js,ts,jsx,tsx,mdx}",
  ],
  theme: {
    extend: {
      colors: {
        brand: {
          50: "#eff4ff",
          100: "#dbe6fe",
          200: "#bfd2fd",
          300: "#93b4fb",
          400: "#6090f7",
          500: "#3b6ff2",
          600: "#2557e6",
          700: "#1d46cc",
          800: "#1e3aa5",
          900: "#1e3482",
        },
        midnight: {
          DEFAULT: "#0d1b36",
          800: "#15264a",
          900: "#0d1b36",
          950: "#091428",
        },
        forest: {
          50: "#eef7f1",
          100: "#d5ebdd",
          200: "#b7dcc6",
          300: "#7bbc94",
          400: "#4f9d70",
          500: "#2f7f54",
          600: "#1a6b4a",
          700: "#155a3e",
          800: "#063a2e",
          900: "#052e24",
          950: "#041f19",
        },
        navy: {
          50: "#f2f5f9",
          100: "#e4ebf3",
          200: "#c5d3e4",
          300: "#97b0cc",
          400: "#6386ae",
          500: "#466894",
          600: "#365379",
          700: "#2d4363",
          800: "#1e293b",
          900: "#111827",
          950: "#101721",
        },
        surface: {
          DEFAULT: "#ffffff",
          muted: "#f4f6f8",
          raised: "#ffffff",
        },
        ink: {
          DEFAULT: "#111827",
          secondary: "#5b6575",
          muted: "#8b93a1",
        },
        line: {
          DEFAULT: "#e6e9ef",
          strong: "#d2d7e0",
        },
        plum: {
          50: "#f5f0ff",
          100: "#ebe0ff",
          500: "#7c5cbf",
          600: "#6b4aa8",
          700: "#5a3d8f",
        },
      },
      fontFamily: {
        sans: ["var(--font-sans)", "Segoe UI", "system-ui", "sans-serif"],
        display: ["var(--font-sans)", "Segoe UI", "system-ui", "sans-serif"],
      },
      boxShadow: {
        panel: "0 1px 2px rgba(16, 24, 40, 0.04), 0 0 0 1px rgba(16, 24, 40, 0.06)",
        tile: "0 1px 2px rgba(16, 24, 40, 0.04)",
        soft: "0 10px 30px rgba(17, 24, 39, 0.06)",
        card: "0 1px 3px rgba(17, 24, 39, 0.05)",
      },
    },
  },
  plugins: [],
};
export default config;
