<script setup lang="ts">
import { deployed, prefs } from "./account";

import { ref, reactive, watch, nextTick, onUnmounted, computed } from "vue";
import { Languages, Settings2 } from "@lucide/vue";
import type { Entry, Page } from "./feed";

type Version = {
  id: number;
  title: string;
  excerpt: string;
  created: number;
  model: string;
  ms: number;
  stale: boolean;
  policy: string;
  version: string;
  glossary: string;
};
type Row = {
  failure?: string;
  source: string;
  active: Version | null;
  versions: Version[];
  outdated: boolean;
};
type Task = {
  id: number;
  priority: number;
  batch: boolean;
  force: boolean;
  model: string;
};
const props = defineProps<{
  listeningMode?: string;
  items: Entry[];
  selected?: number;
  playing?: number;
  queue: number[];
  view: string;
  category?: number;
  feed?: number;
  search?: string;
  live: boolean;
  api: <T>(
    path: string,
    body?: object,
    method?: string,
    signal?: AbortSignal,
  ) => Promise<T>;
}>();
const primary = "Qwen3-8B",
  models = [primary, "HY-MT1.5-7B"];
const modes = ["EN", "双语", "中文"];
const listeningModes = ["en", "en-zh", "zh"] as const;
const emit = defineEmits<{
  outcome: [];
  displaySelection: [mode: (typeof listeningModes)[number]];
}>();
const storage =
  "reader.translation." + (deployed ? "live" : props.live ? "dev3" : "sample");
const mode = ref(Number(prefs.getItem(storage)) || 0);
const policy = ref(prefs.getItem(storage + ".auto") || "visible");
const rows = reactive<Record<number, Row>>({}),
  errors = reactive<Record<number, string>>({});
const overrides = reactive<Record<number, number>>({});
const panel = ref<HTMLDialogElement>(),
  focus = ref<number>(),
  model = ref(primary);
const scope = ref("Loaded articles"),
  selectedIds = ref<number[]>([]);
const loading = ref(false),
  message = ref(""),
  size = ref(0),
  count = ref(0);
const waiting = ref<Task[]>([]),
  running = ref<Task>(),
  paused = ref(false);
const batch = reactive({ total: 0, done: 0, failed: 0, cancelled: false });
const batching = computed(
  () => !!running.value?.batch || waiting.value.some((t) => t.batch),
);
const visible = reactive(new Set<number>());
let disposed = false,
  revision = 0;
function state(id: number) {
  return overrides[id] ?? mode.value;
}
function busy(id: number) {
  return running.value?.id === id || waiting.value.some((t) => t.id === id);
}
function label(id: number) {
  if (busy(id)) return "Translating…";
  if (errors[id]) return "Retry translation";
  if (!rows[id]?.active) return "Translate article";
  return state(id) ? "Hide translation" : "Show translation";
}
function missing(id: number) {
  return busy(id)
    ? "Translating…"
    : errors[id] ||
        (rows[id]?.outdated
          ? "Source updated · translate again"
          : "Translation unavailable · translate");
}
async function refresh(ids: number[]) {
  const data = await props.api<{
    items: Record<number, Row>;
    size: number;
    count: number;
  }>("translation/status", { ids });
  size.value = data.size;
  count.value = data.count;
  for (const [k, row] of Object.entries(data.items)) {
    const id = +k,
      old = rows[id];
    if (row.failure) errors[id] = row.failure;
    else if (old?.source !== row.source || old?.failure) delete errors[id];
    if (old?.source === row.source && old?.active?.id === row.active?.id)
      row.versions = old.versions;
    rows[id] = row;
  }
}
function enqueue(
  id: number,
  priority: number,
  force = false,
  b = false,
  m = primary,
) {
  if (!rows[id] || (!force && rows[id].active) || running.value?.id === id)
    return false;
  const existing = waiting.value.find((t) => t.id === id);
  if (existing) {
    existing.priority = Math.min(priority, existing.priority);
    return false;
  }
  delete errors[id];
  waiting.value.push({ id, priority, force, batch: b, model: m });
  void pump();
  return true;
}
async function pump() {
  if (disposed || running.value) return;
  const q = waiting.value;
  q.sort((a, b) => a.priority - b.priority);
  const index = q.findIndex((t) => !t.batch || !paused.value);
  if (index < 0) return;
  const t = q.splice(index, 1)[0];
  running.value = t;
  const source = rows[t.id].source;
  try {
    const result = await props.api<Row>(
      "translation/" + t.id,
      { source, model: t.model, force: t.force, priority: t.priority },
      "POST",
      AbortSignal.timeout(64000),
    );
    if (rows[t.id]?.source === source) {
      rows[t.id] = result;
      delete errors[t.id];
    }
  } catch (e) {
    if (rows[t.id]?.source === source) errors[t.id] = (e as Error).message;
    if (t.batch) batch.failed++;
  } finally {
    if (!disposed && !waiting.value.length) emit("outcome");
    if (t.batch) batch.done++;
    running.value = undefined;
    if (!waiting.value.length && panel.value?.open)
      void refresh([]).catch(showError);
    auto();
    void pump();
  }
}
function auto() {
  if (disposed) return;
  const ids = props.items.map((x) => x.id),
    last = Math.max(-1, ...ids.map((id, i) => (visible.has(id) ? i : -1)));
  const priorities = new Map<number, number>();
  if (mode.value && policy.value !== "manual") {
    ids.forEach((id, i) => {
      const p =
        id === props.selected
          ? 1
          : id === props.playing
            ? 2
            : visible.has(id)
              ? 3
              : 4;
      if (
        state(id) &&
        !errors[id] &&
        (p < 4 ||
          policy.value === "loaded" ||
          (last >= 0 && i > last && i <= last + 5))
      )
        priorities.set(id, p);
    });
  }
  waiting.value = waiting.value.filter(
    (t) => t.batch || !t.priority || priorities.has(t.id),
  );
  for (const [id, p] of [...priorities].sort((a, b) => a[1] - b[1]))
    enqueue(id, p);
}
const observer = new IntersectionObserver((changes) => {
  for (const c of changes) {
    const id = Number((c.target as HTMLElement).dataset.track);
    if (c.isIntersecting) visible.add(id);
    else visible.delete(id);
  }
  auto();
});
function showError(e: unknown) {
  message.value = (e as Error).message;
}
watch(
  () => props.items.map(({ id, title, excerpt }) => ({ id, title, excerpt })),
  async (items, previous) => {
    const prior = new Map(previous?.map((item) => [item.id, item]));
    for (const item of items) {
      const old = prior.get(item.id);
      if (old && (old.title !== item.title || old.excerpt !== item.excerpt)) {
        delete rows[item.id];
        delete errors[item.id];
        waiting.value = waiting.value.filter((task) => task.id !== item.id);
      }
    }
    const n = ++revision;
    observer.disconnect();
    visible.clear();
    try {
      for (let k = 0; k < items.length; k += 500)
        await refresh(items.slice(k, k + 500).map((x) => x.id));
      if (n !== revision || disposed) return;
      await nextTick();
      document
        .querySelectorAll("article[data-track]")
        .forEach((el) => observer.observe(el));
      auto();
    } catch (e) {
      showError(e);
    }
  },
  { immediate: true, flush: "post" },
);
watch(() => [props.selected, props.playing], auto);
watch(policy, (v) => {
  prefs.setItem(storage + ".auto", v);
  auto();
});
onUnmounted(() => {
  disposed = true;
  observer.disconnect();
});
watch(
  () => props.listeningMode,
  (value) => {
    if (!value) return;
    const display = value === "en" ? 0 : value === "zh" ? 2 : 1;
    if (mode.value !== display) void change(display, false);
  },
);
async function change(n: number, fromDisplay = true) {
  const anchor = [...document.querySelectorAll("article[data-track]")].find(
    (x) => x.getBoundingClientRect().bottom > 80,
  );
  const top = anchor?.getBoundingClientRect().top;
  mode.value = n;
  if (fromDisplay) emit("displaySelection", listeningModes[n]);
  prefs.setItem(storage, String(n));
  for (const id in overrides) delete overrides[id];
  auto();
  await nextTick();
  if (anchor && top !== undefined)
    window.scrollBy(0, anchor.getBoundingClientRect().top - top);
}
function toggle(id: number) {
  if (busy(id)) return;
  if (!rows[id]) {
    void refresh([id])
      .then(() => {
        if (rows[id]) toggle(id);
      })
      .catch(showError);
    return;
  }
  if (!rows[id].active || errors[id]) {
    overrides[id] = state(id) || 1;
    enqueue(id, 0, !!rows[id].active);
  } else overrides[id] = state(id) ? 0 : 1;
  auto();
}
async function open(id?: number) {
  focus.value = id;
  model.value = primary;
  message.value = "";
  panel.value?.showModal();
  try {
    await refresh([]);
    if (id) rows[id] = await props.api<Row>("translation/" + id);
  } catch (e) {
    showError(e);
  }
}
async function edit(action: string, v: Version) {
  const i = focus.value;
  if (
    !i ||
    !confirm(
      action === "restore"
        ? "Restore this translation?"
        : "Delete this version permanently?",
    )
  )
    return;
  try {
    rows[i] = await props.api<Row>(
      "translation/" + i,
      { version: v.id, source: rows[i].source, action },
      "PUT",
    );
    delete errors[i];
    if (!rows[i].active) overrides[i] = 0;
    await refresh([]);
  } catch (e) {
    showError(e);
  }
}
async function clear() {
  if (!confirm("Delete all translations and version history for this library?"))
    return;
  try {
    await props.api("translation?confirmation=clear", {}, "DELETE");
    policy.value = "manual";
    for (const id in rows) {
      rows[id].active = null;
      rows[id].versions = [];
      rows[id].outdated = false;
    }
    await refresh([]);
  } catch (e) {
    showError(e);
  }
}
function regenerate(id: number) {
  if (
    confirm(
      "Generate a new version with " +
        model.value +
        "? The previous version will remain in history.",
    )
  ) {
    overrides[id] = state(id) || 1;
    enqueue(id, 0, true, false, model.value);
  }
}
async function prepare(force: boolean) {
  loading.value = true;
  message.value = "";
  try {
    let ids = props.items.map((x) => x.id);
    if (scope.value === "Playback queue") ids = [...props.queue];
    if (scope.value === "Selected unread")
      ids = props.items
        .filter(
          (x) => x.status === "unread" && selectedIds.value.includes(x.id),
        )
        .map((x) => x.id);
    if (scope.value === "All matching" || scope.value === "Current category") {
      const view = scope.value === "Current category" ? "all" : props.view;
      const query =
        "entries?view=" +
        view +
        "&limit=100" +
        (props.category ? "&category=" + props.category : "") +
        (props.feed ? "&feed=" + props.feed : "") +
        (props.search ? "&search=" + encodeURIComponent(props.search) : "");
      ids = [];
      for (let offset = 0; offset < 500; offset += 100) {
        const page = await props.api<Page>(query + "&offset=" + offset);
        if (page.total > 500)
          throw Error("More than 500 articles. Narrow this filter first.");
        ids.push(...page.items.map((x) => x.id));
        if (offset + page.items.length + (page.omitted ?? 0) >= page.total)
          break;
      }
    }
    ids = [...new Set(ids)];
    if (ids.length > 500) throw Error("Choose at most 500 articles.");
    // A restored audio queue may include entries outside the current filter.
    if (scope.value === "Playback queue") {
      await refresh(ids);
      for (const id of ids) if (!rows[id]) await props.api("entries/" + id);
    }
    await refresh(ids);
    const target = ids.filter(
      (id) => rows[id] && !busy(id) && (force || !rows[id].active),
    );
    if (!target.length) {
      message.value = "No eligible articles in this selection.";
      return;
    }
    if (
      force &&
      !confirm(
        "Regenerate " +
          target.length +
          " translations with " +
          model.value +
          "? Earlier versions remain available.",
      )
    )
      return;
    paused.value = false;
    Object.assign(batch, {
      total: target.length,
      done: 0,
      failed: 0,
      cancelled: false,
    });
    for (const id of target)
      enqueue(id, 5, force, true, force ? model.value : primary);
  } catch (e) {
    showError(e);
  } finally {
    loading.value = false;
  }
}
function cancel() {
  waiting.value = waiting.value.filter((t) => !t.batch);
  batch.cancelled = true;
  paused.value = false;
  void pump();
}
function key(e: KeyboardEvent, id?: number) {
  if (panel.value?.open) return true;
  const k = e.key.toLowerCase();
  if (k === "b" && !e.shiftKey && !e.altKey) void change((mode.value + 1) % 3);
  else if (k === "t" && e.altKey) void open();
  else if (k === "t" && id) {
    if (e.shiftKey) void open(id);
    else toggle(id);
  } else return false;
  e.preventDefault();
  return true;
}
defineExpose({
  refresh,
  state,
  rows,
  errors,
  busy,
  label,
  toggle,
  open,
  missing,
  key,
});
</script>
<template>
  <div class="language-strip">
    <div role="group" aria-label="Reading language">
      <button
        v-for="(name, i) in modes"
        :key="name"
        :aria-pressed="mode === i"
        :title="['English', 'Bilingual', 'Simplified Chinese'][i]"
        @click="change(i)"
      >
        {{ name }}
      </button>
    </div>
    <button
      title="Prepare translations"
      aria-label="Prepare translations"
      @click="open()"
    >
      <Languages /><Settings2 :size="15" />
    </button>
    <small class="meta" aria-live="polite">{{
      running ? "Translating…" : batching ? "Paused" : message
    }}</small>
  </div>
  <dialog
    ref="panel"
    class="translation-panel"
    aria-labelledby="translation-heading"
  >
    <div class="flex justify-between items-center">
      <h2 id="translation-heading">
        {{ focus ? "Translation history" : "Prepare translations" }}
      </h2>
      <button @click="panel?.close()">Close</button>
    </div>
    <p class="meta">
      {{ count }} versions · {{ (size / 1024).toFixed(1) }} KiB · Local Studio
    </p>
    <label v-if="!focus"
      >Automatic preparation<select v-model="policy">
        <option value="manual">Manual</option>
        <option value="visible">Visible + next five</option>
        <option value="loaded">Loaded articles</option>
      </select></label
    >
    <label v-if="!focus"
      >Articles<select v-model="scope" :disabled="loading">
        <option>Loaded articles</option>
        <option>All matching</option>
        <option :disabled="!category">Current category</option>
        <option>Playback queue</option>
        <option>Selected unread</option>
      </select></label
    >
    <div
      v-if="!focus && scope === 'Selected unread'"
      class="translation-selection"
    >
      <label
        v-for="item in items.filter((x) => x.status === 'unread')"
        :key="item.id"
        ><input type="checkbox" v-model="selectedIds" :value="item.id" />{{
          item.title
        }}</label
      >
    </div>
    <label
      >Regeneration model<select v-model="model">
        <option v-for="m in models" :key="m">{{ m }}</option>
      </select></label
    >
    <p role="status">{{ message }}</p>
    <template v-if="focus">
      <button
        class="primary"
        :disabled="busy(focus)"
        @click="regenerate(focus)"
      >
        {{ busy(focus) ? "Translating…" : "Regenerate translation" }}
      </button>
      <p role="alert">{{ errors[focus] }}</p>
      <section
        v-for="v in rows[focus]?.versions"
        :key="v.id"
        class="translation-version"
      >
        <b
          >{{
            v.stale
              ? "Outdated"
              : v.id === rows[focus]?.active?.id
                ? "Active"
                : "Previous"
          }}
          · {{ v.model }}</b
        >
        <p class="meta">
          #{{ v.id }} · {{ new Date(v.created).toLocaleString() }} ·
          {{ v.ms }} ms · {{ v.policy }}
        </p>
        <p lang="zh-Hans">{{ v.title }}<br />{{ v.excerpt }}</p>
        <button
          v-if="!v.stale && v.id !== rows[focus]?.active?.id"
          :disabled="busy(focus)"
          @click="edit('restore', v)"
        >
          Restore
        </button>
        <button :disabled="busy(focus)" @click="edit('remove', v)">
          Delete version
        </button>
      </section>
    </template>
    <template v-else>
      <p class="meta">
        Prepare missing uses Qwen3. Existing translations stay in place.
      </p>
      <div class="flex flex-wrap gap-2">
        <button
          class="primary"
          :disabled="loading || batching"
          @click="prepare(false)"
        >
          Prepare missing
        </button>
        <button :disabled="loading || batching" @click="prepare(true)">
          Batch regenerate…
        </button>
      </div>
      <div v-if="batch.total">
        <progress :value="batch.done" :max="batch.total"></progress>
        <p>
          {{ batch.done }} / {{ batch.total }} · {{ batch.failed }} failed
          {{ batch.cancelled ? "· Cancelled" : "" }}
        </p>
      </div>
      <div v-if="batching" class="flex gap-2">
        <button
          @click="
            paused = !paused;
            pump();
          "
        >
          {{ paused ? "Resume" : "Pause" }}</button><button @click="cancel">
          Cancel pending
        </button>
      </div>
      <button
        v-if="count"
        :disabled="loading || !!running || !!waiting.length"
        @click="clear"
      >
        Clear translations…
      </button>
    </template>
  </dialog>
</template>
