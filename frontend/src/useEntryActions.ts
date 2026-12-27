import { ref, reactive, watch, type Ref } from "vue";
import type { Entry, Counts } from "./feed";

export type Action = "star" | "status" | "state";
type Result = {
  entry: Entry;
  counts?: Counts | null;
  background?: boolean;
  refreshCounts?: boolean;
  outcome?: string;
  warning: string | null;
};
type Request = <T>(
  path: string,
  body?: object,
  method?: string,
  signal?: AbortSignal,
) => Promise<T>;

export function useEntryActions(
  api: Request,
  counts: Ref<Counts | undefined>,
  signed: Ref<boolean>,
  editable: Ref<boolean>,
  busy: Ref<boolean>,
  context = (): {
    live?: boolean;
    category?: number;
    target?: number;
    autoRead?: boolean;
    find?: (id: number) => Entry | undefined;
  } => ({}),
) {
  const pending = ref<{ id: number; action: Action }>();
  const uncertain = reactive(new Set<number>());
  const lastWrite = ref("");
  const resultLabel = ref("None");
  const historyOk = ref<boolean>();
  const slow = ref(false);
  const notice = ref("");
  let epoch = 0;
  let expires = 0;
  let controller: AbortController | undefined;
  let counterGeneration = 0;
  let counterTimer: ReturnType<typeof setTimeout> | undefined;
  let counterRequest: AbortController | undefined;
  let countsDue = false;
  let session = 0;
  const historyChecks = new Map<number, AbortController>();
  function cancelCounts() {
    counterGeneration++;
    clearTimeout(counterTimer);
    counterRequest?.abort();
    countsDue = false;
  }
  function scheduleCounts() {
    const current = counterGeneration;
    const category = context().category;
    countsDue = true;
    counterTimer = setTimeout(async () => {
      const request = new AbortController();
      counterRequest = request;
      const timeout = setTimeout(() => request.abort(), 20000);
      try {
        const data = await api<Counts>(
          "counts" + (category ? "?category=" + category : ""),
          undefined,
          "GET",
          request.signal,
        );
        if (
          current !== counterGeneration ||
          !signed.value ||
          category !== context().category
        )
          return;
        counts.value = data;
        if (Object.values(data.categories).some((n) => n === null))
          notice.value = "Some unread counts are unavailable.";
      } catch {
        if (current !== counterGeneration || !signed.value) return;
        counts.value = undefined;
        notice.value = "Unread counts unavailable. Refresh to retry.";
      } finally {
        clearTimeout(timeout);
        if (current === counterGeneration) countsDue = false;
      }
    }, 500);
  }
  async function checkHistory(id: number) {
    const current = session;
    historyChecks.get(id)?.abort();
    const request = new AbortController();
    historyChecks.set(id, request);
    const timeout = setTimeout(() => request.abort(), 10000);
    let saved = false;
    try {
      saved = (
        await api<{ saved: boolean }>(
          "entries/" + id + "/activity",
          undefined,
          "GET",
          request.signal,
        )
      ).saved;
    } catch {
      /* Report separately from a confirmed mutation. */
    } finally {
      clearTimeout(timeout);
      if (current === session && historyChecks.get(id) === request) {
        historyChecks.delete(id);
        historyOk.value = saved;
        if (!saved)
          notice.value = "Change confirmed. Activity history unavailable.";
      }
    }
  }
  function release() {
    epoch++;
    controller?.abort();
    controller = undefined;
    slow.value = false;
    pending.value = undefined;
  }
  function reset() {
    finished.clear();
    cancelCounts();
    session++;
    for (const request of historyChecks.values()) request.abort();
    historyChecks.clear();
    release();
    uncertain.clear();
    lastWrite.value = "";
    resultLabel.value = "None";
    historyOk.value = undefined;
    notice.value = "";
  }
  function expire() {
    if (!pending.value) return;
    uncertain.add(pending.value.id);
    resultLabel.value = "Uncertain";
    notice.value =
      "State uncertain. Check the article before making another change.";
    counts.value = undefined;
    release();
  }
  function resume() {
    if (Date.now() >= expires) expire();
  }
  const finished = reactive(new Set<number>());
  const allowed = () => signed.value && editable.value && context().autoRead;
  function completed(id: number) {
    if (allowed() && !uncertain.has(id)) finished.add(id);
  }
  // Serialize completions with manual writes and list refreshes, without
  // holding playback while a confirmed change is in flight.
  let draining = false;
  async function drain() {
    if (draining) return;
    draining = true;
    try {
      while (finished.size && allowed() && !busy.value && !pending.value) {
        const id = finished.values().next().value!;
        const current = session;
        let item = context().find?.(id);
        if (!item) {
          try {
            item = await api<Entry>(
              "entries/" + id,
              undefined,
              "GET",
              AbortSignal.timeout(15000),
            );
            if (item.id !== id) throw Error();
          } catch {
            if (current !== session) return;
            finished.delete(id);
            notice.value =
              "Could not check the completed article. Refresh to check its read status.";
            continue;
          }
          if (current !== session || !allowed()) return;
          if (busy.value || pending.value) break;
          item = context().find?.(id) ?? item;
        }
        finished.delete(id);
        if (item.status === "unread" && !uncertain.has(id))
          await perform(item, "status");
      }
    } finally {
      draining = false;
    }
  }
  watch(
    () => [finished.size, busy.value, pending.value, allowed()],
    () => void drain(),
  );
  async function perform(item: Entry, action: Action) {
    if (
      !signed.value ||
      busy.value ||
      pending.value ||
      !editable.value ||
      (uncertain.has(item.id) && action !== "state")
    )
      return;
    const { live, category, target } = context();
    if (target !== undefined && item.id !== target) return;
    const previousDue = countsDue;
    cancelCounts();
    const token = ++epoch;
    controller = new AbortController();
    expires = Date.now() + 20000;
    pending.value = { id: item.id, action };
    notice.value = "";
    const slowTimer = setTimeout(() => {
      if (token === epoch) slow.value = true;
    }, 2000);
    const timeout = setTimeout(() => {
      if (token === epoch) controller?.abort();
    }, 20000);
    const watchdog = setTimeout(() => {
      if (token === epoch) expire();
    }, 25000);
    const body =
      action === "star"
        ? { starred: !item.starred }
        : action === "status"
          ? { status: item.status === "read" ? "unread" : "read" }
          : undefined;
    try {
      const result = await api<Result>(
        "entries/" +
          item.id +
          "/" +
          action +
          (live && category ? "?category=" + category : ""),
        live && body
          ? {
              ...body,
              expected: { status: item.status, starred: item.starred },
            }
          : body,
        body ? "PUT" : "GET",
        controller.signal,
      );
      if (token !== epoch) return;
      if (result.entry.id !== item.id) throw Error("Unexpected article");
      if (result.background) {
        const activity = { ...item.activity, ...result.entry.activity };
        Object.assign(item, result.entry, { activity });
        if (previousDue || result.refreshCounts) scheduleCounts();
        void checkHistory(item.id);
      } else {
        Object.assign(item, result.entry);
        counts.value = result.counts ?? undefined;
        historyOk.value = result.entry.historyAvailable;
      }
      resultLabel.value = result.outcome ?? "Confirmed";
      if (result.outcome === "Confirmed")
        lastWrite.value = new Date().toISOString();
      notice.value = result.warning || "";
      uncertain.delete(item.id);
    } catch (e) {
      if (token !== epoch) return;
      uncertain.add(item.id);
      resultLabel.value = "Unconfirmed";
      counts.value = undefined;
      notice.value =
        e instanceof Error && e.name === "Error"
          ? e.message
          : "Connection interrupted. Article state is uncertain.";
    } finally {
      clearTimeout(slowTimer);
      clearTimeout(timeout);
      clearTimeout(watchdog);
      if (token === epoch) release();
    }
  }
  return {
    cancelCounts,
    lastWrite,
    resultLabel,
    historyOk,
    perform,
    completed,
    pending,
    notice,
    uncertain,
    slow,
    resume,
    reset,
  };
}
