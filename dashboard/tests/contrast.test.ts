// WCAG AA (4.5:1) for the text of the live camera UI, in the light and the dark theme. Reads
// the real colours from globals.css: CSS variables, hex colours and color-mix(in srgb, ...).
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";

const CSS = readFileSync(join(__dirname, "../src/app/globals.css"), "utf8").replace(
  /\/\*[\s\S]*?\*\//g,
  "",
);

type RGB = [number, number, number];

function vars(block: string): Record<string, string> {
  const out: Record<string, string> = {};
  for (const m of block.matchAll(/--([\w-]+):\s*([^;]+);/g)) out[m[1]] = m[2].trim();
  return out;
}

const LIGHT = vars(/^:root\s*\{([^}]*)\}/m.exec(CSS)![1]);
const DARK = {
  ...LIGHT,
  ...vars(/prefers-color-scheme:\s*dark\)\s*\{\s*:root[^{]*\{([^}]*)\}/.exec(CSS)![1]),
};

/** Declarations of the top-level rules (outside @media) whose selector list has `selector`. */
function decl(selector: string, prop: string): string | undefined {
  const top = CSS.replace(/@media[^{]*\{(?:[^{}]*\{[^}]*\})*[^}]*\}/g, "");
  let value: string | undefined;
  for (const m of top.matchAll(/([^{}]+)\{([^}]*)\}/g)) {
    const selectors = m[1].split(",").map((s) => s.trim());
    if (!selectors.includes(selector)) continue;
    const d = new RegExp(`(?:^|;|\\s)${prop}:\\s*([^;]+);`).exec(m[2]);
    if (d) value = d[1].trim(); // the last rule wins, as in the browser
  }
  return value;
}

function hex(h: string): RGB {
  const s = h.replace("#", "");
  return [0, 2, 4].map((i) => parseInt(s.slice(i, i + 2), 16)) as RGB;
}

function resolve(expr: string, theme: Record<string, string>): RGB {
  const e = expr.trim();
  const v = /^var\(--([\w-]+)\)$/.exec(e);
  if (v) return resolve(theme[v[1]], theme);
  if (e.startsWith("#")) return hex(e);
  const mix = /^color-mix\(in srgb,\s*(.+?)\s+(\d+)%,\s*(.+)\)$/.exec(e);
  if (mix) {
    const [a, p, b] = [resolve(mix[1], theme), Number(mix[2]) / 100, resolve(mix[3], theme)];
    return a.map((x, i) => x * p + b[i] * (1 - p)) as RGB;
  }
  throw new Error(`cannot resolve colour ${e}`);
}

function luminance([r, g, b]: RGB): number {
  const ch = (x: number) => {
    const c = x / 255;
    return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
  };
  return 0.2126 * ch(r) + 0.7152 * ch(g) + 0.0722 * ch(b);
}

function contrast(fg: RGB, bg: RGB): number {
  const [a, b] = [luminance(fg), luminance(bg)].sort((x, y) => y - x);
  return (a + 0.05) / (b + 0.05);
}

const CARD = "var(--card)";
const MAP_SOURCE = readFileSync(join(__dirname, "../src/components/MapView.tsx"), "utf8");
// [what, text colour, background]: each taken from the CSS rule that sets it.
const PAIRS: [string, string, string][] = [
  ["table headers", decl(".table th", "color")!, CARD],
  ["lane descriptions", decl(".cam-desc", "color")!, CARD],
  ["not detectable classes", "var(--muted)", CARD],
  ["last known values", decl(".cam-old .table td", "color")!, CARD],
  ["last known notice", decl(".cam-lastknown", "color")!, decl(".cam-lastknown", "background")!],
  ["LIVE badge", decl(".prov-live", "color")!, decl(".prov-live", "background")!],
  ["SYNTHETIC badge", decl(".prov-synth", "color")!, decl(".prov-synth", "background")!],
  // presentation tabs
  ["demand LIVE badge", decl(".badge-live", "color")!, decl(".badge-live", "background")!],
  ["demand RECORDED badge", decl(".badge-rec", "color")!, decl(".badge-rec", "background")!],
  ["demand SYNTHETIC badge", decl(".badge-syn", "color")!, decl(".badge-syn", "background")!],
  ["scorecard met", decl(".status-met", "color")!, CARD],
  ["scorecard partial", decl(".status-partial", "color")!, CARD],
  ["scorecard not met", decl(".status-not_met", "color")!, CARD],
  ["LOS A–C", decl(".los-chip", "color")!, decl(".los-ok", "background")!],
  ["LOS D–E", decl(".los-chip", "color")!, decl(".los-warn", "background")!],
  ["LOS F", decl(".los-chip", "color")!, decl(".los-bad", "background")!],
  ["LOS map marker", decl(".los-mark", "color")!, decl(".los-warn", "background")!],
  ["spillback badge", decl(".los-alert", "color")!, decl(".los-alert", "background")!],
  ["better", decl(".t-green", "color")!, CARD],
  ["worse", decl(".t-bad", "color")!, CARD],
  ["definitions", decl(".glossary dd", "color")!, CARD],
  ["selects", decl(".control-row select", "color")!, decl(".control-row select", "background")!],
  ["selected button", decl(".btn-on", "color")!, decl(".btn-on", "background")!],
  ["ETA countdown", decl(".eta-time", "color")!, CARD],
  ["emergency buttons", decl(".btn-alert", "color")!, CARD],
  ["unselected buttons", decl(".btn-ghost", "color")!, CARD],
  ["own/proxy badge", decl(".badge-plain", "color")!, decl(".badge", "background")!],
  ["mapping badge", decl(".badge-warn", "color")!, decl(".badge-warn", "background")!],
  ["camera column headers", decl(".table th", "color")!, decl(".lvs .src-live", "background")!],
  ["simulation column", decl(".table th", "color")!, decl(".lvs .src-sim", "background")!],
  ["fleet: camera name link", decl(".linkish", "color")!, CARD],
  ["fleet: stream mode", decl(".mode-stream", "color")!, CARD],
  ["fleet: unmapped", decl(".unmapped", "color")!, CARD],
  ["fleet: selected row", "var(--text)", decl(".fleet-table .selected td", "background")!],
  [
    "fleet: selected row link",
    decl(".linkish", "color")!,
    decl(".fleet-table .selected td", "background")!,
  ],
  ["fleet: no-ROI notice", decl(".cam-noroi", "color")!, decl(".cam-noroi", "background")!],
  [
    "fleet: filter fields",
    decl(".fleet-filters select", "color")!,
    decl(".fleet-filters select", "background")!,
  ],
  ["fleet: filter labels", decl(".fleet-filters label", "color")!, CARD],
  ["map: cluster count", decl(".cam-cluster", "color")!, decl(".cam-cluster", "background")!],
  [
    "last known camera cells",
    decl(".lvs .src-old", "color")!,
    decl(".lvs .src-live", "background")!,
  ],
];

describe("contrast of the camera UI (WCAG AA, 4.5:1)", () => {
  for (const [theme, colours] of [
    ["light", LIGHT],
    ["dark", DARK],
  ] as const) {
    it.each(PAIRS)(`${theme}: %s`, (_what, fg, bg) => {
      expect(fg, "colour not found in globals.css").toBeTruthy();
      expect(bg, "background not found in globals.css").toBeTruthy();
      expect(contrast(resolve(fg, colours), resolve(bg, colours))).toBeGreaterThanOrEqual(4.5);
    });
  }

  // Map marker colours sit on the OpenStreetMap tiles (light whatever the theme): they need
  // 3:1 against white (WCAG 1.4.11, non-text contrast).
  it.each([
    ["camera ok", "#1a7f37"],
    ["camera warn", "#9a6700"],
    ["camera bad", "#cf222e"],
    ["camera muted", "#57606a"],
    ["candidate: corridor extension", "#8250df"],
    ["candidate: separate cluster", "#0a7c86"],
  ])("map marker %s stands out from the map (3:1)", (_what, colour) => {
    expect(contrast(hex(colour), hex("#ffffff"))).toBeGreaterThanOrEqual(3);
    expect(CSS + MAP_SOURCE).toContain(colour);
  });

  it("never fades camera values with opacity (it would break the contrast)", () => {
    const camRules = [...CSS.matchAll(/([^{}]*\.(?:cam|lvs|prov)[^{}]*)\{([^}]*)\}/g)];
    expect(camRules.length).toBeGreaterThan(5);
    for (const [, selector, body] of camRules) {
      expect(body, selector.trim()).not.toMatch(/opacity\s*:/);
    }
  });
});
