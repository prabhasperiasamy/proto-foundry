// Starter ESLint rules for the code readability standard
// (governance/standards/code-readability-standard.md).
//
// This is a STARTING POINT. The tech lead owns the live config in the product repo,
// pins the package versions at G3 and may tune the numbers. Each rule below names the
// RD- rule it supports, so a lint error can be traced back to the standard.
//
// Needs: eslint (flat config) and typescript-eslint, both on the technology radar.
import tseslint from "typescript-eslint";

export default tseslint.config(
  ...tseslint.configs.recommended,
  {
    files: ["**/*.ts", "**/*.tsx"],
    rules: {
      // RD-03: one function does one job, in about 40 lines.
      "max-lines-per-function": ["warn", { max: 40, skipBlankLines: true, skipComments: true }],
      // RD-04: one file has one subject, in about 300 lines.
      "max-lines": ["warn", { max: 300, skipBlankLines: true, skipComments: true }],
      // RD-05: nest no deeper than three levels.
      "max-depth": ["error", 3],
      "max-nested-callbacks": ["error", 3],
      // RD-06: keep the number of branches low.
      complexity: ["error", 10],
      // RD-07: four parameters or fewer.
      "max-params": ["error", 4],
      // RD-08: no clever code.
      "no-nested-ternary": "error",
      "no-unneeded-ternary": "error",
      "no-bitwise": "error",
      "no-else-return": "error", // return early instead (RD-05)
      eqeqeq: ["error", "always"],
      "prefer-const": "error",
      // RD-21: strict types, no "any".
      "@typescript-eslint/no-explicit-any": "error",
      "@typescript-eslint/ban-ts-comment": ["error", { "ts-ignore": "allow-with-description" }],
      // RD-22: exported functions state their return type.
      "@typescript-eslint/explicit-module-boundary-types": "error",
      // RD-23: never swallow an error silently.
      "no-empty": ["error", { allowEmptyCatch: false }],
    },
  },
  {
    // Tests may be long, and generated code is never edited by hand (RD-31).
    files: ["**/*.test.ts", "**/*.test.tsx", "**/generated/**"],
    rules: { "max-lines-per-function": "off", "max-lines": "off" },
  },
);
