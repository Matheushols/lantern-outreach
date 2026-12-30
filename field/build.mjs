// Compiles the field app into the static files of Django.
import { cp, rm } from "node:fs/promises";
import { build } from "esbuild";

const output = "../lantern/outreach/static/field";

await rm(output, { recursive: true, force: true });
await cp("public", output, { recursive: true });
await build({
  entryPoints: { app: "src/main.ts", "service-worker": "src/service-worker.ts" },
  outdir: output,
  bundle: true,
  minify: true,
  format: "esm",
  target: ["chrome109", "safari16.4", "firefox115"],
});
