import { describe, expect, it } from "vitest";
import { approachName, sortApproaches } from "../src/lib/approaches";

describe("approaches", () => {
  it("keeps more than four arms, clockwise from north", () => {
    expect(sortApproaches(["W", "E2", "NW", "N", "E", "SE"])).toEqual([
      "N",
      "E",
      "E2",
      "SE",
      "W",
      "NW",
    ]);
  });

  it("names diagonal and second arms", () => {
    expect(approachName("NE")).toBe("North-east");
    expect(approachName("E2")).toBe("East 2");
    expect(approachName("lane_7")).toBe("lane_7");
  });
});
