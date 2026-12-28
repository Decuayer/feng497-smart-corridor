/** Turkish interface: looks up what the components render, so they keep their English source.
 *  Used by the JSX runtime next to this file (tsconfig `jsxImportSource`). */
import type { Lang } from "../i18n";
import { TR } from "./dictionary";

let current: Lang = "en";

/** Set before rendering; the Dashboard re-mounts its content on a change. */
export function setUiLang(lang: Lang): void {
  current = lang;
}

export const uiLang = (): Lang => current;

const HOLE = /\{(\d+)\}/g;
const LETTERS = /\p{L}{2}/u;
/** Stands for an element between the texts of one parent while the whole is looked up. */
const MARK = (i: number) => String.fromCharCode(0xe000 + i);
const MARKS = /[\ue000-\uf8ff]/;

const exact = new Map<string, string>();
type Pattern = { fixed: string[]; out: string; numbers: boolean; letters: number };
const patterns: Pattern[] = [];

for (const [key, value] of Object.entries(TR)) {
  const k = key.trim();
  const out = value.trim();
  if (!k.includes("{0}")) {
    exact.set(k, out);
    continue;
  }
  const letters = k.replace(HOLE, "").replace(/\P{L}/gu, "").length;
  if (letters < 2) continue;
  // "{0} of {1}" would match half the language: only between numbers
  const numbers = letters < 3 && !/^\p{L}/u.test(k);
  patterns.push({ fixed: k.split(/\{\d+\}/), out, numbers, letters });
}
// the pattern with the most fixed text is the most specific one
patterns.sort((a, b) => b.letters - a.letters);

/** The dynamic parts of `text`, or null. One pass from left to right, so that a long text
 *  costs no more than its length (a regular expression with ten holes can take minutes). */
function match(text: string, fixed: string[]): string[] | null {
  if (!text.startsWith(fixed[0])) return null;
  const parts: string[] = [];
  let at = fixed[0].length;
  for (let i = 1; i < fixed.length; i++) {
    const last = i === fixed.length - 1;
    const next = last ? text.length - fixed[i].length : text.indexOf(fixed[i], at);
    if (next < at || (last && !text.endsWith(fixed[i]))) return null;
    const part = text.slice(at, next);
    // a part right after a letter is not the rest of that word ("Mode{0}" is not "Model")
    if (/\p{L}$/u.test(fixed[i - 1]) && /^\p{L}/u.test(part)) return null;
    parts.push(part);
    at = next + fixed[i].length;
  }
  return parts;
}

const cache = new Map<string, string>();
const done = new Set<string>(); // a prop that was translated is rendered again as a child

function lookup(text: string): string {
  const percent = /^([-+−±]?)(\d+(?:\.\d+)?) %$/.exec(text);
  if (percent) return `${percent[1]}%${percent[2]}`;
  if (!LETTERS.test(text)) return text;
  const hit = exact.get(text);
  if (hit !== undefined) return hit;
  for (const p of patterns) {
    const parts = match(text, p.fixed);
    if (!parts) continue;
    if (p.numbers && !parts.every((c) => /^[^\p{L}]*$/u.test(c))) continue;
    return p.out
      .replace(HOLE, (_, i) => translate(parts[Number(i)] ?? ""))
      .replace(/%([+−-])(?=\d)/g, "$1%"); // the sign goes before the percent sign
  }
  // "a · b · c": a list of short facts
  if (text.includes(" · ")) return text.split(" · ").map(translate).join(" · ");
  return text;
}

export function translate(text: string): string {
  if (current !== "tr") return text;
  const known = cache.get(text);
  if (known !== undefined) return known;
  if (done.has(text.trim())) return text;
  const core = text.trim();
  const result = core ? text.replace(core, () => lookup(core)) : text;
  if (cache.size > 5000) {
    cache.clear(); // texts with changing numbers
    done.clear();
  }
  if (result !== text) done.add(result.trim());
  cache.set(text, result);
  return result;
}

/** Children of an element: a sentence with dynamic parts is translated as a whole, so that the
 *  parts can change their order; elements between the texts keep their place in the sentence. */
export function translateChildren(children: unknown): unknown {
  if (typeof children === "string") return translate(children);
  if (!Array.isArray(children) || !children.some((c) => typeof c === "string")) return children;
  const isText = (c: unknown) => typeof c === "string" || typeof c === "number";
  const isEmpty = (c: unknown) => c === null || c === undefined || typeof c === "boolean";
  const joined = children
    .map((c, i) => (isText(c) ? String(c) : isEmpty(c) ? "" : MARK(i)))
    .join("");
  let result = translate(joined);
  if (result === joined)
    result = joined
      .split(/([\ue000-\uf8ff])/)
      .map((s) => (MARKS.test(s) ? s : translate(s)))
      .join("");
  if (result === joined) return children.map((c) => (typeof c === "string" ? translate(c) : c));
  return result
    .split(/([\ue000-\uf8ff])/)
    .filter(Boolean)
    .map((s) => (MARKS.test(s) ? children[s.charCodeAt(0) - 0xe000] : s));
}

const TEXT_PROPS = [
  "title",
  "sub",
  "label",
  "unit",
  "aria-label",
  "placeholder",
  "hint",
  "alt",
  "data-label",
  "note",
] as const;

export function translateProps(
  type: unknown,
  props: Record<string, unknown>,
): Record<string, unknown> {
  if (current !== "tr" || !props) return props;
  const out = { ...props };
  if (
    type !== "style" &&
    type !== "script" &&
    type !== "code" &&
    type !== "option" &&
    "children" in out
  )
    out.children = translateChildren(out.children);
  if (type === "option") {
    // the text of an option is also its value when none is given
    if (out.value === undefined && typeof out.children === "string") out.value = out.children;
    out.children = translateChildren(out.children);
  }
  for (const p of TEXT_PROPS) if (typeof out[p] === "string") out[p] = translate(out[p] as string);
  // axis titles of the charts: label={{ value: "..." }}
  const label = out.label as { value?: unknown } | null | undefined;
  if (label && typeof label === "object" && typeof label.value === "string")
    out.label = { ...label, value: translate(label.value) };
  // names of chart series; a form field keeps its name
  if (typeof type !== "string" && typeof out.name === "string") out.name = translate(out.name);
  return out;
}
