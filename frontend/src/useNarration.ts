import { reactive, onUnmounted, watch, ref } from "vue";
import type { Entry } from "./feed";
export type Inputs = {
  items: Entry[];
  reveal: (id: number) => Promise<void>;
  view: string;
  category?: number;
  selected?: number;
  api: <T>(path: string, body?: object, method?: string) => Promise<T>;
};
export type Job = {
  id: string;
  state: string;
  clip: string;
  previous?: string;
  fallback: boolean;
  offline: boolean;
  error: string;
  unavailable?: boolean;
};
export function useNarration(p: Inputs) {
  const status = reactive<Record<number, string>>({}),
    notice = ref(""),
    previous = ref<{ id: number; clip: string }>();
  const pending = new Map<number, Promise<Job>>();
  let closed = false,
    recovery = 0,
    snapshot = 0;
  async function refresh() {
    clearTimeout(recovery);
    let poll = false;
    const rev = ++snapshot,
      ids = p.items.map((i) => i.id);
    for (let i = 0; i < ids.length; i += 100) {
      const states = await p.api<Record<number, string>>("audio/status", {
        ids: ids.slice(i, i + 100),
      });
      if (rev !== snapshot) return;
      for (const [id, state] of Object.entries(states))
        if (!pending.has(+id)) {
          status[+id] = state;
          if (state === "generating") poll = true;
        }
    }
    if (poll && !closed) recovery = window.setTimeout(check, 1500);
  }
  function check() {
    void refresh().catch(() => {
      notice.value = "Audio status unavailable";
      for (const id of p.items.map((i) => i.id))
        if (!pending.has(id) && status[id] === "generating")
          status[id] = "failed";
    });
  }
  watch(() => p.items.map((i) => [i.id, i.title, i.excerpt]), check, {
    immediate: true,
  });
  onUnmounted(() => {
    closed = true;
    clearTimeout(recovery);
  });
  async function request(id: number, mode: "play" | "prepare" | "regenerate") {
    const before = status[id];
    status[id] = "generating";
    try {
      let job = await p.api<Job>(
        "entries/" + id + "/audio" + (mode === "play" ? "" : "/" + mode),
        {},
      );
      let delay = 40;
      while (["queued", "generating"].includes(job.state)) {
        await new Promise((r) => setTimeout(r, delay));
        if (closed) throw Error("Stopped");
        job = await p.api<Job>("audio/jobs/" + job.id);
        delay = Math.min(800, delay * 1.45);
      }
      if (job.state !== "ready") {
        if (job.previous && mode !== "prepare")
          previous.value = { id, clip: job.previous };
        throw Object.assign(Error(job.error), { individual: !job.unavailable });
      }
      status[id] = job.offline ? "offline" : "cached";
      return job;
    } catch (e) {
      status[id] = mode === "prepare" ? before || "missing" : "failed";
      throw e;
    } finally {
      pending.delete(id);
    }
  }
  function generate(
    id: number,
    mode: "play" | "prepare" | "regenerate" = "play",
  ): Promise<Job> {
    const old = pending.get(id);
    if (old)
      return mode === "play"
        ? old.catch((e) => {
            if (e.message === "Preparation deferred")
              return generate(id, "play");
            throw e;
          })
        : old;
    const result = request(id, mode);
    pending.set(id, result);
    return result;
  }
  return { status, notice, previous, refresh, generate };
}
