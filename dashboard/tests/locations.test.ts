import { readFileSync } from "node:fs";
import { beforeEach, describe, expect, it } from "vitest";
import { locate, prettyId } from "../src/lib/locations";
import { isPilot, setRegistry, type Light } from "../src/lib/registry";

// The file the backend serves at /registry (generated from shared/contracts).
const file = new URL("../../backend/app/contracts/registry.json", import.meta.url);
const LIGHTS: Light[] = JSON.parse(readFileSync(file, "utf-8")).intersections;
const PILOT_IDS = ["alsancak_station", "lozan", "montro", "basmane", "cankaya", "konak_pier"];

describe("locations", () => {
  beforeEach(() => setRegistry(LIGHTS));

  it("has a position for every light, inside the pilot bbox", () => {
    expect(LIGHTS.length).toBe(24);
    for (const { id } of LIGHTS) {
      const [lat, lon] = locate(id);
      expect(lat).toBeGreaterThanOrEqual(38.415);
      expect(lat).toBeLessThanOrEqual(38.441);
      expect(lon).toBeGreaterThanOrEqual(27.125);
      expect(lon).toBeLessThanOrEqual(27.155);
    }
  });

  it("knows the pilots", () => {
    expect(LIGHTS.filter((l) => isPilot(l.id)).map((l) => l.id)).toEqual(PILOT_IDS);
    setRegistry([]);
    expect(isPilot("anything")).toBe(true); // registry not loaded yet
  });

  it("places unknown ids deterministically", () => {
    expect(locate("mystery")).toEqual(locate("mystery"));
  });

  it("uses the registry name, or prettifies the id", () => {
    expect(prettyId("cankaya")).toBe("Çankaya");
    setRegistry([]);
    expect(prettyId("konak_pier")).toBe("Konak Pier");
  });
});
