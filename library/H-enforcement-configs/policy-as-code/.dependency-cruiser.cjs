// dependency-cruiser rules: the architecture boundaries, checked on every pull request.
// STATUS: run locally on sample code with dependency-cruiser 18.9.0 and TypeScript 6.0.3.
// It does NOT support TypeScript 7: with it the tool reads no files and still passes, so the
// CI step fails when zero modules were checked.
// Folder names follow the proposed layout in governance/standards/README.md; confirm them at G3.

/** @type {import('dependency-cruiser').IConfiguration} */
module.exports = {
  forbidden: [
    {
      // FE-02, IA-01: the browser app talks to the backend over HTTP. It never imports server code.
      name: "web-app-imports-no-server-code",
      comment: "apps/web must not import from services/ or connectors/. Call the backend-for-frontend instead.",
      severity: "error",
      from: { path: "^apps/web/" },
      to: { path: "^(services|connectors)/" },
    },
    {
      // FE-02: components render; hooks and api modules fetch.
      name: "components-do-not-call-the-api",
      comment: "A component must not import an api module directly. Use a hook.",
      severity: "error",
      from: { path: "^apps/web/src/features/[^/]+/components/" },
      to: { path: "^apps/web/src/(features/[^/]+|shared)/api/" },
    },
    {
      // F-008 ADR-005: the shared security rules package is domain code, so it also imports nothing outward.
      name: "security-domain-imports-nothing-outward",
      comment: "packages/security-domain must not import a connector, a mock, a service or an HTTP or vendor module.",
      severity: "error",
      from: { path: "^packages/security-domain/", pathNot: "\\.(test|spec)\\.[jt]sx?$|/__tests__/|/tests?/" },
      to: { path: "^(connectors|mocks|services)/|^(node:)?https?$|node_modules/(@microsoft/microsoft-graph-client|@azure/(?!identity)|axios|pg|mssql)" },
    },
    {
      // BE-03, BE-04: imports point inward. Domain code knows nothing about HTTP, vendors or stores.
      name: "domain-imports-nothing-outward",
      comment: "Domain code must not import the api layer, a connector or a vendor SDK.",
      severity: "error",
      from: { path: "^services/[^/]+/src/domain/" },
      to: { path: "^services/[^/]+/src/api/|^connectors/|node_modules/(@microsoft/microsoft-graph-client|@azure/(?!identity)|axios|pg|mssql)" },
    },
    {
      // IA-02, CF-02: vendor SDKs live inside connectors only.
      name: "vendor-sdks-stay-in-connectors",
      comment: "Only a connector may import a vendor SDK. The one exception is the web app's folder of approved direct calls (NFR-INT-06).",
      severity: "error",
      from: { pathNot: "^connectors/|^apps/web/src/shared/direct/" },
      to: { path: "node_modules/(@microsoft/microsoft-graph-client|@pnp/)" },
    },
    {
      // CF-04: one connector does not reach into another.
      name: "connectors-are-independent",
      comment: "A connector must not import another connector. The shared framework in connectors/shared/ is allowed.",
      severity: "error",
      from: { path: "^connectors/([^/]+)/" },
      to: { path: "^connectors/", pathNot: "^connectors/($1|shared)/" },
    },
    {
      // NFR-INT-10, CF-17: mock code is test code. Nothing that ships may depend on it.
      name: "product-code-never-imports-mocks",
      comment: "apps, services, connectors and packages must not import from mocks/. Tests may.",
      severity: "error",
      from: { path: "^(apps|services|connectors|packages)/", pathNot: "\\.(test|spec)\\.[jt]sx?$|/__tests__/|/tests?/" },
      to: { path: "^mocks/" },
    },
    {
      name: "no-circular-dependencies",
      comment: "Circular imports make code hard to read and test (RD-01).",
      severity: "error",
      from: {},
      to: { circular: true },
    },
  ],
  options: {
    doNotFollow: { path: "node_modules" },
    tsPreCompilationDeps: true,
    exclude: { path: "(^|/)(dist|build|generated)/" },
  },
};
