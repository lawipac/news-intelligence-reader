import { ref, reactive, type Ref } from "vue";
import type { Entry, Counts } from "./feed";

export type Action = "star" | "status" | "state";
type Result = { entry: Entry; counts: Counts; warning: string | null };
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
) {
  const pending = ref<{ id: number; action: Action }>();
  const uncertain = reactive(new Set<number>());
  const slow = ref(false);
  const notice = ref("");
  let epoch = 0;
  let expires = 0;
  let controller: AbortController | undefined;
  function release() {
    epoch++;
    controller?.abort();
    controller = undefined;
    slow.value = false;
    pending.value = undefined;
  }
  function reset() {
    release();
    uncertain.clear();
    notice.value = "";
  }
  function expire() {
    if (!pending.value) return;
    uncertain.add(pending.value.id);
    notice.value =
      "State uncertain. Check the article before making another change.";
    counts.value = undefined;
    release();
  }
  function resume() {
    if (Date.now() >= expires) expire();
  }
  async function perform(item: Entry, action: Action) {
    if (
      !signed.value ||
      busy.value ||
      pending.value ||
      !editable.value ||
      (uncertain.has(item.id) && action !== "state")
    )
      return;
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
        "entries/" + item.id + "/" + action,
        body,
        body ? "PUT" : "GET",
        controller.signal,
      );
      if (token !== epoch) return;
      if (result.entry.id !== item.id) throw Error("Unexpected article");
      Object.assign(item, result.entry);
      counts.value = result.counts;
      notice.value = result.warning || "";
      uncertain.delete(item.id);
    } catch (e) {
      if (token !== epoch) return;
      uncertain.add(item.id);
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
  return { perform, pending, notice, uncertain, slow, resume, reset };
}
