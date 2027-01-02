import { prefs } from "./account";
import { computed, ref, onUnmounted } from "vue";
import type { Inputs } from "./useNarration";
export type Language = "en" | "zh";
export const modes = {
  en: "English",
  zh: "中文",
  "en-zh": "English → 中文",
  "zh-en": "中文 → English",
};
export type Mode = keyof typeof modes;
export function tracks(mode: Mode) {
  return mode.split("-") as Language[];
}
export function following(mode: Mode, current: Language, done: Language[]) {
  const list = tracks(mode);
  if (!list.includes(current)) return;
  return list.find((l) => l !== current && !done.includes(l));
}
export type Track = {
  id: number;
  title?: string;
  state: "waiting" | "played" | "failed" | "skipped";
  verify?: boolean;
};
type Saved = {
  language?: Language;
  mode?: Mode;
  override?: Mode | null;
  done?: Language[];
  heard?: Language[];
  covered?: number;
  recording?: string;
  rows: Track[];
  current: number;
  position: number;
  listened: number;
  complete: boolean;
};
type Session = {
  queue?: Saved;
  gap: number;
  lookahead?: number;
  limit: number;
  reverse: boolean;
};
export function unique(rows: Track[], limit: number) {
  const seen = new Set<number>();
  return rows
    .filter((r) => {
      if (seen.has(r.id)) return false;
      seen.add(r.id);
      return true;
    })
    .slice(0, limit);
}
// A late arrival or tied timestamps can change the order of a fresh snapshot.
// Preserve the visible order of eligible IDs, then append the remaining snapshot.
export function visibleFirst<T extends { id: number }>(
  visible: { id: number }[],
  snapshot: T[],
) {
  const remaining = new Map(snapshot.map((row) => [row.id, row]));
  const ordered: T[] = [];
  for (const { id } of visible) {
    const row = remaining.get(id);
    if (row) {
      ordered.push(row);
      remaining.delete(id);
    }
  }
  return [...ordered, ...remaining.values()];
}
export function useListeningQueue(p: Inputs) {
  const savedMode = prefs.getItem("reader.mode") as Mode;
  const mode = ref<Mode>(
    p.mandarin && Object.hasOwn(modes, savedMode) ? savedMode : "en",
  );
  const language = ref<Language>(tracks(mode.value)[0]),
    done = ref<Language[]>([]),
    covered = ref(0),
    heard = ref<Language[]>([]),
    override = ref<Mode>(),
    recording = ref("");
  const rows = ref<Track[]>([]),
    current = ref<number>(),
    position = ref(0),
    listened = ref(0),
    complete = ref(false);
  const lookahead = ref(5);
  const gap = ref(1200),
    limit = ref(500),
    reverse = ref(false),
    recover = ref(false),
    warning = ref(""),
    clearFailed = ref(false),
    drawer = ref(false);
  const index = computed(() =>
    rows.value.findIndex((r) => r.id === current.value),
  );
  const track = computed(() => rows.value[index.value]);
  const summary = computed(() =>
    ["played", "skipped", "failed"]
      .map((s) => rows.value.filter((r) => r.state === s).length + " " + s)
      .join(" · "),
  );
  let changed = false,
    disposed = false,
    chain = Promise.resolve();
  onUnmounted(() => {
    disposed = true;
  });
  async function restore() {
    try {
      const s = await p.api<Session>("listening/session");
      if (disposed || changed) return;
      lookahead.value = s.lookahead ?? 5;
      gap.value = s.gap;
      limit.value = s.limit;
      reverse.value = s.reverse;
      if (s.queue) {
        const q = s.queue;
        rows.value = q.rows.map((r) => ({
          ...r,
          verify: true,
          title: p.items.find((i) => i.id === r.id)?.title,
        }));
        if (p.mandarin) {
          language.value = q.language ?? "en";
          override.value = q.override ?? undefined;
          done.value = q.done ?? [];
          covered.value = q.covered ?? 0;
          heard.value = q.heard ?? [];
          recording.value = q.recording ?? "";
          if (q.mode) mode.value = q.mode;
        }
        current.value = q.current;
        position.value = q.position;
        listened.value = q.listened;
        complete.value = q.complete;
        recover.value = !q.complete;
      }
    } catch {
      if (!disposed && !changed) warning.value = "Saved queue unavailable";
    }
  }
  void restore();
  let latestSave = 0;
  function persist(cursor = current.value) {
    changed = true;
    const save = ++latestSave;
    clearFailed.value = false;
    const data = {
      rows: rows.value.map(({ id, state }) => ({ id, state })),
      ...(p.mandarin
        ? {
            mode: mode.value,
            language:
              cursor === current.value ? language.value : tracks(mode.value)[0],
            override: cursor === current.value ? override.value : null,
            recording: cursor === current.value ? recording.value : "",
            covered: cursor === current.value ? covered.value : 0,
            heard: cursor === current.value ? [...heard.value] : [],
            done: cursor === current.value ? done.value : [],
          }
        : {}),
      current: cursor ?? null,
      position: cursor === current.value ? position.value : 0,
      listened: listened.value,
      complete: complete.value,
    };
    chain = chain
      .then(async () => {
        if (!disposed) await p.api("listening/session", data, "PUT");
      })
      .catch(() => {
        if (disposed || save !== latestSave) return;
        if (!data.rows.length && !rows.value.length) clearFailed.value = true;
        else if (rows.value.length) warning.value = "Could not save listening position.";
      });
  }
  async function resolve(row: Track) {
    if (!row.verify) return;
    const item = await p.api<{ title: string }>("listening/resolve/" + row.id);
    row.title = item.title;
    row.verify = false;
  }
  async function snapshot(mode: string) {
    const query = new URLSearchParams({ view: p.view });
    if (p.feed) query.set("feed", String(p.feed));
    if (p.search) query.set("search", p.search);
    if (p.category) query.set("category", String(p.category));
    const selected = p.selected;
    warning.value = "";
    let more = false;
    let list = p.items.map(({ id, title }) => ({ id, title }));
    if (mode !== "loaded") {
      const data = await p.api<{
        rows: Track[];
        partial: boolean;
        total: number;
      }>("listening/snapshot?" + query);
      list = visibleFirst(list, data.rows).map(({ id, title }) => ({
        id,
        title: title || "Article " + id,
      }));
      more = mode === "all" && data.partial && data.total > list.length;
      if (data.partial && !more)
        warning.value =
          "Partial queue · " + list.length + " of " + data.total + " collected";
    }
    if (reverse.value) list.reverse();
    if (mode === "focused") {
      const start = list.findIndex((r) => r.id === selected);
      if (start < 0)
        throw Error("Focused article is outside the collected queue.");
      list = list.slice(start);
    }
    if (!list.length) throw Error("No matching articles.");
    if (list.length > limit.value)
      warning.value = "Queue limited to " + limit.value;
    return {
      more,
      list: unique(
        list.map((r) => ({ ...r, state: "waiting" })),
        limit.value,
      ),
    };
  }
  return {
    mode,
    language,
    done,
    covered,
    heard,
    recording,
    override,
    rows,
    current,
    position,
    listened,
    complete,
    index,
    track,
    summary,
    gap,
    lookahead,
    limit,
    reverse,
    recover,
    warning,
    clearFailed,
    drawer,
    persist,
    resolve,
    snapshot,
    collect: async (mode: string) => (await snapshot(mode)).list,
  };
}
