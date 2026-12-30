import nextPlugin from "@next/eslint-plugin-next";

export default [
  {
    ignores: [
      ".next/**",
      "node_modules/**",
      "lib/api-client/**",
      "coverage/**",
      "playwright-report/**",
      "test-results/**",
    ],
  },
  nextPlugin.configs["core-web-vitals"],
  {
    rules: {
      "react/no-unescaped-entities": "off",
    },
  },
];
