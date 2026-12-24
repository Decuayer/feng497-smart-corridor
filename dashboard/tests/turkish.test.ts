import { afterEach, describe, expect, it } from "vitest";
import { sources, texts } from "../scripts/ui-texts.mjs";
import { TR } from "../src/lib/tr/dictionary";
import { setUiLang, translate, translateChildren, translateProps } from "../src/lib/tr/translate";

afterEach(() => setUiLang("en"));

describe("Turkish interface", () => {
  it("leaves English alone", () => {
    expect(translate("Sign out")).toBe("Sign out");
    expect(translateChildren(["Demand ", 40, " %"])).toEqual(["Demand ", 40, " %"]);
  });

  it("translates whole sentences and lets their parts change order", () => {
    setUiLang("tr");
    expect(translate("Demand 80 %")).toBe("Talep %80");
    expect(translateChildren(["Page ", 1, " of ", 5, " (", 84, " cameras)"])).toEqual([
      "Sayfa 1 / 5 (84 kamera)",
    ]);
    const code = { type: "code" };
    expect(translateChildren(["No cameras configured. They come from ", code, "."])).toEqual([
      "Tanımlı kamera yok. Liste ",
      code,
      " dosyasından gelir.",
    ]);
  });

  it("translates the parts of composed texts", () => {
    setUiLang("tr");
    expect(translate("Drivers lose 25 % less time in the evening overload.")).toBe(
      "Sürücüler akşam aşırı yükünde %25 daha az zaman kaybediyor.",
    );
    expect(translate("Fixed-time · Off-peak · demand: IZUM profile · ×2")).toBe(
      "Sabit süreli · Zirve dışı · talep: İZUM profili · ×2",
    );
  });

  it("does not translate its own output again", () => {
    setUiLang("tr");
    const once = translate("Waiting to enter the model");
    expect(once).toBe("Modele girmeyi bekleyenler");
    expect(translate(once)).toBe(once);
    expect(translate("Model of the camera")).toBe("Model of the camera");
  });

  it("stays fast on long texts", () => {
    setUiLang("tr");
    const t0 = performance.now();
    for (let i = 0; i < 20; i++) translate(`${i} (a) · b, `.repeat(200));
    expect(performance.now() - t0).toBeLessThan(1000);
  });

  it("does not touch names, ids and unknown texts", () => {
    setUiLang("tr");
    for (const s of ["Alsancak Station", "Loss of signal at Lozan", "alsancak_station", "{0}"])
      expect(translate(s)).toBe(s);
    expect(translateProps("input", { name: "Speed", value: "All" })).toEqual({
      name: "Speed",
      value: "All",
    });
    // the text of an option stays its value
    expect(translateProps("option", { children: "All" })).toEqual({
      children: "Tümü",
      value: "All",
    });
  });

  it("keeps every dynamic part of a text", () => {
    const holes = (s: string) =>
      [...s.matchAll(/\{\d+\}/g)]
        .map((m) => m[0])
        .sort()
        .join();
    for (const [en, tr] of Object.entries(TR)) expect([en, holes(tr)]).toEqual([en, holes(en)]);
  });

  it("has an entry for every text in the components", () => {
    // file names, commands and proper names stay as they are
    const same = /^(LOS|[\w./-]+\.(py|json)|(make|python -m) .*|\{0\} (km|ms))$/;
    const keys = new Set(Object.keys(TR).map((k) => k.trim()));
    const missing = sources("src")
      .flatMap((f) => texts(f).map(([kind, s]) => ({ f, kind, s: s.trim() })))
      .filter(({ kind, s }) => kind === "children" && !same.test(s) && !keys.has(s))
      // a tooltip of several lines is looked up line by line
      .filter(({ s }) =>
        s
          .split(/\{\d+\}| · /)
          .some((x) => /\p{L}{3}/u.test(x) && ![...keys].some((k) => k.includes(x.trim()))),
      );
    expect(missing).toEqual([]);
  });
});
