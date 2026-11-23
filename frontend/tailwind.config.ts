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
        canvas: "#D9D9D9",
        "card-olive": "#C2C944",
        "card-olive-hover": "#B3BA3C",
        "card-rose": "#C69A9A",
        "card-rose-hover": "#B88D8D",
      },
    },
  },
  plugins: [],
};
export default config;
