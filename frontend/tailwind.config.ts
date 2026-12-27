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
        paper: "#FAF7F2",
        card: "#FFFFFF",
        warm: "#E5DDD0",
        ink: "#1C1917",
        "muted-ink": "#645E57",
        terracotta: "#C2593F",
        "terracotta-tint": "#FBF0EC",
        forest: "#1E3F35",
        "forest-tint": "#E8F0ED",
        sage: "#8A9A86",
        "sage-tint": "#EEF2EC",
        blush: "#F4C8C2",
      },
      fontFamily: {
        serif: ["var(--font-newsreader)", "Georgia", "serif"],
        sans: ["var(--font-inter)", "system-ui", "sans-serif"],
        mono: ["var(--font-jetbrains-mono)", "ui-monospace", "monospace"],
      },
      boxShadow: {
        tactile:
          "0 2px 10px -2px rgba(28, 25, 23, 0.05), 0 1px 3px 0 rgba(28, 25, 23, 0.03)",
        "tactile-hover":
          "0 10px 24px -6px rgba(28, 25, 23, 0.09), 0 4px 8px -2px rgba(28, 25, 23, 0.04)",
      },
    },
  },
  plugins: [],
};

export default config;
