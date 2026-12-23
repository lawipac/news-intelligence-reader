import { ref } from "vue";
import { test, expect, vi, afterEach } from "vitest";
import { useEntryActions } from "./useEntryActions";
import { title, type Entry, type Counts } from "./feed";

afterEach(() => {
  vi.useRealTimers();
});

test("watchdog releases the UI, suppresses duplicates and ignores a late reply", async () => {
  vi.useFakeTimers();
  const counts = ref<Counts>();
  const item = { id: 2, starred: false } as Entry;
  let resolve!: (value: unknown) => void;
  const stalled = new Promise((done) => (resolve = done));
  const api = vi
    .fn()
    .mockReturnValueOnce(stalled)
    .mockResolvedValue({ entry: item, counts: { unread: 8 } });
  const actions = useEntryActions(
    api,
    counts,
    ref(true),
    ref(true),
    ref(false),
  );
  const request = actions.perform(item, "star");
  await actions.perform(item, "star");
  expect(api).toHaveBeenCalledTimes(1);
  vi.advanceTimersByTime(2100);
  expect(actions.slow.value).toBe(true);
  vi.advanceTimersByTime(18000);
  expect(api.mock.calls[0][3].aborted).toBe(true);
  vi.advanceTimersByTime(5000);
  expect(actions.pending.value).toBeUndefined();
  expect(actions.uncertain.has(2)).toBe(true);
  await actions.perform(item, "star");
  expect(api).toHaveBeenCalledTimes(1);
  await actions.perform(item, "state");
  expect(api.mock.calls[1][2]).toBe("GET");
  resolve({ entry: { ...item, starred: true }, counts: { unread: 1 } });
  await request;
  expect(item.starred).toBe(false);
  expect(counts.value?.unread).toBe(8);
  expect(actions.uncertain.size).toBe(0);
});
test("resuming a suspended client clears expired locks", () => {
  vi.useFakeTimers();
  const actions = useEntryActions(
    () => new Promise(() => {}),
    ref(),
    ref(true),
    ref(true),
    ref(false),
  );
  void actions.perform({ id: 7 } as Entry, "status");
  vi.setSystemTime(Date.now() + 60000);
  actions.resume();
  expect(actions.pending.value).toBeUndefined();
  expect(actions.uncertain.has(7)).toBe(true);
});
test("title scopes unread counts and hides zero", () => {
  const counts = {
    unread: 12,
    starredUnread: 3,
    categories: { 7: 5 },
    starredCategories: { 7: 0 },
  };
  const category = { id: 7, title: "Sydney" };
  expect(title(counts, "all", category)).toMatch(/^\(5\) Sydney/);
  expect(title(counts, "starred")).toMatch(/^\(3\) Starred/);
  expect(title(counts, "starred", category)).toBe(
    "Sydney — Starred — News Intelligence Reader",
  );
});
