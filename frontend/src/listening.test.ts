import { expect, test } from "vitest";
import { unique, following, tracks, visibleFirst } from "./useListeningQueue";
import { clock } from "./useAudioPlayer";
test("queue deduplicates by ID in source order before limiting", () => {
  const rows = [3, 3, 1, 2].map((id) => ({ id, state: "waiting" as const }));
  expect(unique(rows, 2).map((r) => r.id)).toEqual([3, 1]);
  expect(rows.length).toBe(4);
});
test("listening time formats without wrapping at one hour", () => {
  expect(clock(3605.9)).toBe("60:05");
  expect(clock(NaN)).toBe("0:00");
});
test("bilingual routing avoids repeats when the global order changes", () => {
  expect(tracks("zh-en")).toEqual(["zh", "en"]);
  expect(following("en-zh", "en", ["en"])).toBe("zh");
  expect(following("zh-en", "en", ["en", "zh"])).toBeUndefined();
  expect(following("zh", "en", ["en"])).toBeUndefined();
  expect(following("en", "en", [])).toBeUndefined();
});

test("Play All preserves displayed order without reviving retained read articles", () => {
  const ids = (...values: number[]) => values.map((id) => ({ id }));
  const snapshot = ids(10, 7, 8, 6, 5);
  const visible = ids(8, 9, 7, 6);
  const frozen = visibleFirst(visible, snapshot);
  visible.reverse();
  expect(frozen).toEqual(ids(8, 7, 6, 10, 5));
  expect(snapshot).toEqual(ids(10, 7, 8, 6, 5));
});
