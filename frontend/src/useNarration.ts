import { reactive, onUnmounted, watch, ref } from "vue";
import type { Entry } from "./feed";
export type Inputs = {
  turnPage: (
    played: ReadonlySet<number>,
    seen: ReadonlySet<number>,
    refill: boolean,
    current: () => boolean,
  ) => Promise<Entry[]>;
  completed?: (id: number) => void;
  mandarin?: boolean;
  translatedAudio?: (id: number) => void;
  items: Entry[];
  reveal: (
    id: number,
    current: () => boolean,
    ahead?: boolean,
  ) => Promise<void>;
  view: string;
  category?: number;
  feed?: number;
  search?: string;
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
  recorded?: { provider: string; voice: string; speed: number };
};
export function useNarration(p: Inputs) {
  const status = reactive<Record<number, string>>({}),
    notice = ref(""),
    previous = ref<{ id: number; clip: string }>();
  const details = reactive<Record<number, string>>({});
  type Meta = {
    voice: string;
    mix?: string;
    speed: number;
    created: number;
    duration: number;
    bytes: number;
  };
  async function metadata(ids: number[]) {
    const rows = await p.api<Record<number, Meta>>("audio/metadata", { ids });
    if (!rows) return;
    for (const id of ids) {
      const m = rows[id];
      if (m)
        details[id] = [
          m.voice,
          m.mix,
          m.speed + "×",
          new Date(m.created * 1000).toLocaleString(),
          m.duration.toFixed(1) + " s",
          Math.ceil(m.bytes / 1024) + " KB",
        ]
          .filter(Boolean)
          .join(" · ");
      else delete details[id];
    }
  }
  let speculative: Job | undefined;
  function withdraw() {
    if (speculative?.state === "queued")
      void p
        .api("audio/jobs/" + speculative.id + "/withdraw", {})
        .catch(() => {});
    speculative = undefined;
  }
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
      const cached = Object.keys(states)
        .map(Number)
        .filter((id) => states[id] === "cached");
      if (cached.length) void metadata(cached).catch(() => {});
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
  async function request(
    id: number,
    mode: "play" | "prepare" | "regenerate" | "second",
  ) {
    const before = status[id];
    status[id] = "generating";
    try {
      let job = await p.api<Job>(
        "entries/" + id + "/audio" + (mode === "play" ? "" : "/" + mode),
        {},
      );
      if (mode === "prepare") speculative = job;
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
      void metadata([id]).catch(() => {});
      return job;
    } catch (e) {
      status[id] = mode === "prepare" ? before || "missing" : "failed";
      throw e;
    } finally {
      if (mode === "prepare") speculative = undefined;
      pending.delete(id);
    }
  }
  function generate(
    id: number,
    mode: "play" | "prepare" | "regenerate" | "second" = "play",
  ): Promise<Job> {
    const old = pending.get(id);
    if (old && mode === "play" && speculative?.state === "queued") {
      speculative = undefined;
      return request(id, "play");
    }
    if (old)
      return mode === "play"
        ? old.catch((e) => {
            if (
              e.message === "Preparation deferred" ||
              e.message === "Preparation withdrawn"
            )
              return generate(id, "play");
            throw e;
          })
        : old;
    const result = request(id, mode);
    pending.set(id, result);
    return result;
  }
  const zhDetails = reactive<Record<number, string>>({});
  const zhStatus = reactive<Record<number, string>>({});
  async function narrate(
    id: number,
    lang: string,
    mode: "play" | "prepare" | "second" | "regenerate" = "play",
  ) {
    if (lang === "en") return generate(id, mode);
    if (!p.mandarin) throw Error("Mandarin unavailable");
    zhStatus[id] = "generating";
    try {
      let job = await p.api<Job>("mandarin/" + id + "/" + mode, {});
      p.translatedAudio?.(id);
      let delay = 50;
      const deadline = Date.now() + 420000;
      while (["queued", "generating"].includes(job.state)) {
        await new Promise((r) => setTimeout(r, delay));
        if (closed || Date.now() > deadline)
          throw Error("Mandarin preparation timed out");
        job = await p.api<Job>("audio/jobs/" + job.id);
        delay = Math.min(800, delay * 1.45);
      }
      if (job.state !== "ready")
        throw Error(job.error || "Mandarin unavailable");
      zhStatus[id] = "cached";
      if (job.recorded)
        zhDetails[id] =
          "中文 · " + job.recorded.voice + " · " + job.recorded.speed + "×";
      return job;
    } catch (e) {
      zhStatus[id] = "failed";
      throw e;
    }
  }
  return {
    zhStatus,
    zhDetails,
    narrate,
    details,
    withdraw,
    status,
    notice,
    previous,
    refresh,
    generate,
  };
}
