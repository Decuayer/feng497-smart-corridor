import { describe, expect, it } from "vitest";
import { LOCATIONS, locate, prettyId } from "../src/lib/locations";

// Keep in sync with shared/contracts/intersections.yaml
const PILOT_IDS = ["alsancak_station", "lozan", "montro", "basmane", "cankaya", "konak_pier"];

describe("locations", () => {
  it("has a position for every pilot intersection, inside the pilot bbox", () => {
    for (const id of PILOT_IDS) {
      const [lat, lon] = LOCATIONS[id];
      expect(lat).toBeGreaterThanOrEqual(38.415);
      expect(lat).toBeLessThanOrEqual(38.441);
      expect(lon).toBeGreaterThanOrEqual(27.125);
      expect(lon).toBeLessThanOrEqual(27.155);
    }
  });

  it("places unknown ids deterministically", () => {
    expect(locate("mystery")).toEqual(locate("mystery"));
  });

  it("prettifies ids", () => {
    expect(prettyId("konak_pier")).toBe("Konak Pier");
  });
});
