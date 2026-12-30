// Compiles the field app into the static files of Django.
import { cp, readFile, rm, writeFile } from "node:fs/promises";
import { build } from "esbuild";

const output = "../lantern/outreach/static/field";

// The office pages use one library, two fonts and some icons, served from here like the rest.
const vendor = "../lantern/organization/static/vendor";
const fonts = "node_modules/@fontsource-variable";
await cp("node_modules/htmx.org/dist/htmx.min.js", `${vendor}/htmx.min.js`);
await cp(`${fonts}/nunito/files/nunito-latin-wght-normal.woff2`, `${vendor}/nunito.woff2`);
await cp(
  `${fonts}/bricolage-grotesque/files/bricolage-grotesque-latin-wght-normal.woff2`,
  `${vendor}/bricolage.woff2`,
);

/** Our name for each icon, and its name in Lucide. */
const ICONS = {
  day: "sun",
  dashboard: "layout-dashboard",
  phone: "smartphone",
  phones: "tablet-smartphone",
  shifts: "moon-star",
  start: "footprints",
  encounters: "hand-heart",
  services: "gift",
  distinct_clients: "users",
  outcomes: "house",
  cases: "folder-heart",
  target: "target",
  reports: "chart-column",
  review: "clipboard-check",
  imports: "file-up",
  log: "eye",
  administration: "settings",
  todo: "list-checks",
  coming: "calendar-days",
  lost: "search",
  rest: "coffee",
  consent: "handshake",
  referral: "send",
  note: "notebook-pen",
  done: "circle-check",
  attention: "circle-alert",
};
const symbols = Object.entries(ICONS).map(async ([id, name]) => {
  const icon = await readFile(`node_modules/lucide-static/icons/${name}.svg`, "utf8");
  const drawing = icon.slice(icon.indexOf(">", icon.indexOf("<svg")) + 1, icon.lastIndexOf("</svg>"));
  const pen = 'fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"';
  return `<symbol id="${id}" viewBox="0 0 24 24" ${pen} stroke-linejoin="round">${drawing.trim()}</symbol>`;
});
await writeFile(
  `${vendor}/icons.svg`,
  `<svg xmlns="http://www.w3.org/2000/svg"><!-- Lucide, ISC License -->${(await Promise.all(symbols)).join("")}</svg>\n`,
);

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
