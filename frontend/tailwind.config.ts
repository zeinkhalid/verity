import type { Config } from "tailwindcss";

const withAlpha = (varName: string) => `rgb(var(${varName}) / <alpha-value>)`;

const config: Config = {
  content: ["./src/**/*.{js,ts,jsx,tsx,mdx}"],
  theme: {
    extend: {
      colors: {
        // Editorial Verity Core Palette (Light Default + Dark Mode)
        canvas: withAlpha("--v-canvas"),
        surface: withAlpha("--v-surface"),
        card: withAlpha("--v-card"),
        border: withAlpha("--v-border"),
        "border-strong": withAlpha("--v-border-strong"),

        ink: withAlpha("--v-ink"),
        "ink-secondary": withAlpha("--v-ink-secondary"),
        "ink-muted": withAlpha("--v-ink-muted"),

        cta: withAlpha("--v-cta"),
        "cta-hover": withAlpha("--v-cta-hover"),
        "on-cta": withAlpha("--v-on-cta"),

        sage: withAlpha("--v-sage"),
        "sage-soft": withAlpha("--v-sage-soft"),
        terracotta: withAlpha("--v-terracotta"),
        "terracotta-soft": withAlpha("--v-terracotta-soft"),

        // Muted Editorial Semantic / Status Palette
        "status-success": withAlpha("--v-success"),
        "status-success-bg": withAlpha("--v-success-bg"),
        "status-warning": withAlpha("--v-warning"),
        "status-warning-bg": withAlpha("--v-warning-bg"),
        "status-error": withAlpha("--v-error"),
        "status-error-bg": withAlpha("--v-error-bg"),
        "status-info": withAlpha("--v-info"),
        "status-info-bg": withAlpha("--v-info-bg"),
      },
      borderRadius: {
        sm: "6px",
        DEFAULT: "10px",
        md: "12px",
        lg: "14px",
        xl: "18px",
        full: "9999px",
      },
      spacing: {
        "gutter-xs": "4px",
        "gutter-sm": "8px",
        "gutter-md": "12px",
        "gutter-lg": "16px",
        "gutter-xl": "20px",
        section: "24px",
      },
      fontFamily: {
        editorial: ['"Instrument Serif"', "Georgia", "serif"],
        display: ['"Plus Jakarta Sans"', "Inter", "system-ui", "sans-serif"],
        title: ['"Plus Jakarta Sans"', "Inter", "system-ui", "sans-serif"],
        body: ["Inter", '"Plus Jakarta Sans"', "system-ui", "sans-serif"],
        label: ["Inter", '"Plus Jakarta Sans"', "system-ui", "sans-serif"],
        excerpt: ["Inter", '"Plus Jakarta Sans"', "system-ui", "sans-serif"],
        mono: ['"JetBrains Mono"', "ui-monospace", "SFMono-Regular", "monospace"],
      },
      fontSize: {
        "title-lg": ["24px", { lineHeight: "30px", letterSpacing: "-0.025em", fontWeight: "600" }],
        "title-md": ["17px", { lineHeight: "23px", letterSpacing: "-0.02em", fontWeight: "600" }],
        "title-sm": ["14.5px", { lineHeight: "20px", letterSpacing: "-0.014em", fontWeight: "600" }],
        "body-md": ["14.5px", { lineHeight: "22px", letterSpacing: "-0.006em", fontWeight: "400" }],
        "body-sm": ["13px", { lineHeight: "19px", letterSpacing: "-0.002em", fontWeight: "400" }],
        "label-lg": ["14px", { lineHeight: "18px", letterSpacing: "-0.01em", fontWeight: "500" }],
        "label-md": ["12px", { lineHeight: "16px", letterSpacing: "-0.004em", fontWeight: "500" }],
        "excerpt-md": ["15.5px", { lineHeight: "25px", letterSpacing: "0px", fontWeight: "400" }],
        "excerpt-sm": ["13.5px", { lineHeight: "21px", letterSpacing: "0px", fontWeight: "400" }],
        "mono-sm": ["12px", { lineHeight: "16px", letterSpacing: "0px", fontWeight: "500" }],
      },
      boxShadow: {
        editorial: "0 1px 2px rgba(30, 34, 26, 0.04)",
        "editorial-md": "0 4px 16px -4px rgba(30, 34, 26, 0.06)",
      },
      transitionDuration: {
        "state-change": "160ms",
      },
    },
  },
  plugins: [],
};

export default config;
