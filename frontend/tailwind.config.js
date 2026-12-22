/** Design tokens mirror the CSS variables declared in src/styles.css */
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        bg: "var(--bg)",
        panel: "var(--panel)",
        head: "var(--head)",
        line: "var(--line)",
        line2: "var(--line2)",
        fg: "var(--fg)",
        dim: "var(--dim)",
        mute: "var(--mute)",
        amber: "var(--amber)",
        up: "var(--up)",
        down: "var(--down)",
        warn: "var(--warn)",
        info: "var(--info)",
        cyan: "var(--cyan)",
        violet: "var(--violet)",
      },
      fontFamily: {
        mono: ['"IBM Plex Mono"', "ui-monospace", "Menlo", "monospace"],
        sans: ['"IBM Plex Sans Condensed"', '"Arial Narrow"', "system-ui", "sans-serif"],
      },
      fontSize: { "2xs": ["10px", "13px"], xs: ["11px", "15px"], sm: ["12px", "16px"] },
    },
  },
  plugins: [],
};
