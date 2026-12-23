import { expect, test } from "vitest";
import { merge, stamp, type Entry } from "./feed";
test("deduplicates pages", () => {
  const a = { id: 1 } as Entry;
  expect(merge([a], [a])).toEqual([a]);
});
test("labels future and absent dates", () => {
  expect(stamp("2027-01-01T00:00:00Z", 0)).toContain("Future");
  expect(stamp(null)).toBe("Date unavailable");
});
