// Lists every text the dashboard can show, as keys of src/lib/tr/dictionary.ts:
//   node scripts/ui-texts.mjs            all keys, one JSON string per line with its file
// Texts are JSX children (dynamic parts become {0}, {1}, ...), text props, and string or
// template literals that read like a label. src/lib/tr/dictionary.test.ts checks the coverage.
import fs from "node:fs";
import path from "node:path";
import { createRequire } from "node:module";

const ts = createRequire(import.meta.url)("typescript");
export const TEXT_PROPS = new Set([
  "title",
  "sub",
  "label",
  "name",
  "unit",
  "aria-label",
  "placeholder",
  "hint",
  "alt",
  "data-label",
  "note",
  "text",
  "caption",
  "empty",
  "help",
  "summary",
  "value",
]);

/** JSX whitespace rule: lines are trimmed and joined with one blank, empty lines vanish. */
export function jsxText(raw) {
  const lines = raw.split(/\r?\n/);
  return lines
    .map((l, i) => {
      let s = l.replace(/\t/g, " ");
      if (i > 0) s = s.replace(/^ +/, "");
      if (i < lines.length - 1) s = s.replace(/ +$/, "");
      return s;
    })
    .filter(Boolean)
    .join(" ");
}

const words = (s) => /[A-Za-z]{2}/.test(s.replace(/\{\d+\}/g, "").replace(/&\w+;/g, ""));
const entity = (s) =>
  s
    .replace(/&quot;/g, '"')
    .replace(/&apos;|&rsquo;/g, "'")
    .replace(/&amp;/g, "&")
    .replace(/&lt;/g, "<")
    .replace(/&gt;/g, ">")
    .replace(/&nbsp;/g, "\u00a0")
    .replace(/&middot;/g, "·");

export function texts(file) {
  const src = ts.createSourceFile(
    file,
    fs.readFileSync(file, "utf8"),
    ts.ScriptTarget.Latest,
    true,
    ts.ScriptKind.TSX,
  );
  const out = [];
  const template = (n) =>
    ts.isTemplateExpression(n)
      ? n.head.text + n.templateSpans.map((s, i) => `{${i}}` + s.literal.text).join("")
      : n.text;
  const visit = (n) => {
    if (ts.isImportDeclaration(n) || ts.isTypeNode(n)) return;
    if (ts.isJsxElement(n) || ts.isJsxFragment(n)) {
      const pieces = [];
      for (const c of n.children) {
        if (ts.isJsxText(c)) {
          const s = entity(jsxText(c.text));
          if (s) pieces.push(s);
        } else if (ts.isJsxExpression(c)) {
          if (!c.expression) continue;
          if (ts.isStringLiteral(c.expression)) pieces.push(c.expression.text);
          else pieces.push(null);
        } else pieces.push(null);
      }
      let i = 0;
      const key = pieces.map((p) => p ?? `{${i++}}`).join("");
      if (pieces.some((p) => p && words(p))) out.push(["children", key]);
    }
    const literal =
      ts.isStringLiteral(n) || ts.isNoSubstitutionTemplateLiteral(n) || ts.isTemplateExpression(n);
    if (literal) {
      const p = n.parent;
      const s = template(n);
      const attr = ts.isJsxAttribute(p)
        ? p
        : ts.isJsxExpression(p) && ts.isJsxAttribute(p.parent)
          ? p.parent
          : null;
      if (ts.isJsxExpression(p) && !attr && ts.isStringLiteral(n)) return; // part of the children above
      if (attr) {
        if (TEXT_PROPS.has(attr.name.getText()) && words(s)) out.push(["prop", s]);
      } else if (words(s)) out.push(["string", s]);
    }
    ts.forEachChild(n, visit);
  };
  visit(src);
  return out;
}

export function sources(dir) {
  return fs.readdirSync(dir, { withFileTypes: true }).flatMap((e) => {
    const p = path.join(dir, e.name);
    if (e.isDirectory()) return e.name === "tr" ? [] : sources(p);
    return /\.tsx?$/.test(e.name) && !/\.test\.|\.d\.ts/.test(e.name) ? [p] : [];
  });
}

if (import.meta.url === `file://${encodeURI(process.argv[1])}`) {
  for (const f of sources("src"))
    for (const [kind, s] of texts(f)) console.log(`${f}\t${kind}\t${JSON.stringify(s)}`);
}
