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

test("live mutations send expected state and retain confirmation when counts fail", async () => {
  const counts = ref<Counts>();
  const entry = { id: 42, status: "unread", starred: false } as Entry;
  const api = vi.fn().mockResolvedValue({
    entry: { ...entry, status: "read", historyAvailable: false },
    counts: null,
    outcome: "Confirmed",
    warning: "Unread counts unavailable.",
  });
  const actions = useEntryActions(
    api,
    counts,
    ref(true),
    ref(true),
    ref(false),
    () => ({ live: true, target: 42, category: 7 }),
  );
  await actions.perform({ ...entry, id: 12 }, "status");
  expect(api).not.toHaveBeenCalled();
  await actions.perform(entry, "status");
  expect(api).toHaveBeenCalledWith(
    "entries/42/status?category=7",
    { status: "read", expected: { status: "unread", starred: false } },
    "PUT",
    expect.any(AbortSignal),
  );
  expect(entry.status).toBe("read");
  expect(counts.value).toBeUndefined();
  expect(actions.historyOk.value).toBe(false);
  expect(actions.notice.value).toContain("unavailable");
  expect(actions.uncertain.size).toBe(0);
  expect(actions.lastWrite.value).toBeTruthy();
  actions.reset();
  expect(actions.lastWrite.value).toBe("");
});
test("unconfirmed changes isolate one article while another remains usable", async () => {
  const api = vi
    .fn()
    .mockRejectedValueOnce(Error("Check state"))
    .mockResolvedValueOnce({
      entry: { id: 2, starred: true },
      outcome: "Confirmed",
    });
  const actions = useEntryActions(
    api,
    ref(),
    ref(true),
    ref(true),
    ref(false),
    () => ({ live: true }),
  );
  const entry = { id: 1, status: "unread", starred: false } as Entry;
  await actions.perform(entry, "star");
  expect(entry.starred).toBe(false);
  await actions.perform(entry, "star");
  const other = { ...entry, id: 2 };
  await actions.perform(other, "star");
  expect(other.starred).toBe(true);
  expect(api).toHaveBeenCalledTimes(2);
  expect(actions.uncertain.has(1)).toBe(true);
});

test("batch counts after confirmation and ignore a superseded response", async () => {
  vi.useFakeTimers();
  let finish!: (value: unknown) => void;
  const first = new Promise((resolve) => (finish = resolve));
  const counts = ref<Counts>();
  const item = {
    id: 1,
    starred: false,
    status: "unread",
    activity: {},
  } as Entry;
  let reads = 0;
  const api = vi.fn(async (path: string) => {
    if (path.endsWith("activity")) return { saved: true };
    if (path.startsWith("counts"))
      return ++reads === 1 ? first : { unread: 12, categories: {} };
    return {
      entry: { ...item, starred: !item.starred },
      background: true,
      refreshCounts: true,
      outcome: "Confirmed",
    };
  });
  const a = useEntryActions(
    api as Parameters<typeof useEntryActions>[0],
    counts,
    ref(true),
    ref(true),
    ref(false),
    () => ({ live: true }),
  );
  await a.perform(item, "star");
  expect(item.starred).toBe(true);
  expect(a.pending.value).toBeUndefined();
  await vi.advanceTimersByTimeAsync(400);
  await a.perform(item, "star");
  await vi.advanceTimersByTimeAsync(499);
  expect(reads).toBe(0);
  await vi.advanceTimersByTimeAsync(1);
  expect(reads).toBe(1);
  await a.perform(item, "star");
  await vi.advanceTimersByTimeAsync(500);
  expect(counts.value?.unread).toBe(12);
  finish({ unread: 99, categories: {} });
  await vi.advanceTimersByTimeAsync(1);
  expect(counts.value?.unread).toBe(12);
  await a.perform(item, "star");
  a.reset();
  await vi.advanceTimersByTimeAsync(501);
  expect(reads).toBe(2);
});

test("failed background counts leave confirmed state usable", async () => {
  vi.useFakeTimers();
  const item = { id: 1, starred: true, status: "unread" } as Entry;
  const api = vi
    .fn()
    .mockResolvedValueOnce({
      entry: { ...item, starred: false },
      background: true,
      refreshCounts: true,
      outcome: "Confirmed",
    })
    .mockResolvedValueOnce({ saved: true })
    .mockRejectedValueOnce(Error("offline"));
  const a = useEntryActions(
    api,
    ref(),
    ref(true),
    ref(true),
    ref(false),
    () => ({ live: true }),
  );
  await a.perform(item, "star");
  await vi.advanceTimersByTimeAsync(501);
  expect(a.notice.value).toContain("counts unavailable");
  expect(a.uncertain.size).toBe(0);
  expect(item.starred).toBe(false);
  expect(api.mock.calls.filter((c) => c[2] === "PUT")).toHaveLength(1);
});

test("completion waits for refresh, never toggles a read article and checks offscreen status", async () => {
  const busy = ref(true),
    enabled = ref(true);
  const item = { id: 3, status: "unread", starred: true } as Entry;
  const api = vi
    .fn()
    .mockResolvedValueOnce({ ...item })
    .mockResolvedValueOnce({ entry: { ...item, status: "read" } });
  const a = useEntryActions(api, ref(), ref(true), ref(true), busy, () => ({
    live: true,
    autoRead: enabled.value,
    find: (id) =>
      id === 4 ? ({ ...item, id, status: "read" } as Entry) : undefined,
  }));
  a.completed(3);
  a.completed(3);
  a.completed(4);
  await Promise.resolve();
  expect(api).not.toHaveBeenCalled();
  busy.value = false;
  await vi.waitFor(() => expect(api).toHaveBeenCalledTimes(2));
  expect(api.mock.calls[0][0]).toBe("entries/3");
  expect(api.mock.calls[1].slice(0, 3)).toEqual([
    "entries/3/status",
    { status: "read", expected: { status: "unread", starred: true } },
    "PUT",
  ]);
  enabled.value = false;
  a.completed(5);
  await Promise.resolve();
  expect(api).toHaveBeenCalledTimes(2);
});
