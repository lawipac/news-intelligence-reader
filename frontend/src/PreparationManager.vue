<script setup lang="ts">
import { ref, computed, watch, onUnmounted } from "vue";
import StudioStatus from "./StudioStatus.vue";
import type { Inputs } from "./useNarration";
import type { Track } from "./useListeningQueue";
const props = defineProps<
  Pick<Inputs, "api" | "items" | "category" | "selected"> & {
    collect: (scope: string) => Promise<Track[]>;
    sample: boolean;
    queue: Track[];
  }
>();
const emit = defineEmits<{ update: [] }>();
type Plan = {
  mode: string;
  persistent: boolean;
  days: number | null;
  start: number | null;
  end: number | null;
  categories: number[];
  enabled: boolean;
  view: string;
  category?: number;
  minutes: number;
  cycle: number;
  daily: number;
};
type Batch = {
  id: string;
  state: string;
  ready: number;
  cached: number;
  remaining: number;
  total: number;
  failed: number;
  error: string;
  reason: string;
  force: boolean;
  priority: number;
  eta: number | null;
  mode?: string;
  replacement?: string;
  assets?: {
    asset: string;
    total: number;
    completed: number;
    failed: number;
    hits: number;
    retries: number;
  }[];
  created: number;
};
type Summary = {
  bilingual: boolean;
  persistent: boolean;
  storage: Record<string, number>;
  cycles: { started: number; outcome: string; selected: number }[];
  batches: Batch[];
  cache: { bytes: number; limit: number };
  schedule: Plan;
  armed: boolean;
  due: number;
  metrics: Record<string, { median: number; p95: number }>;
};
const dialog = ref<HTMLDialogElement>(),
  scope = ref("loaded"),
  chosen = ref<number[]>([]),
  data = ref<Summary>(),
  plan = ref<Plan>(),
  error = ref(""),
  busy = ref(false),
  device = ref("");
const tabs = ["Overview", "Batches", "Schedule", "System status"];
const tab = ref("Overview"),
  mode = ref("bilingual"),
  replace = ref("both");
const profiles: Record<string, string> = {
  bilingual: "Bilingual",
  english: "English only",
  translation: "Translation only",
  mandarin: "Mandarin only",
};
const names: Record<string, string> = {
  en: "English audio",
  text: "Translation",
  zh: "Mandarin audio",
};
const replacements: Record<string, string> = {
  both: "Translation + Mandarin audio",
  english: "English audio",
  mandarin: "Mandarin audio",
  translation: "Translation only",
  bilingual: "All three assets",
};
const keys: Record<string, string[]> = {
  english: ["en"],
  translation: ["text"],
  mandarin: ["text", "zh"],
  bilingual: ["en", "text", "zh"],
};
const details = ref<
  Record<
    string,
    {
      article: number;
      asset: string;
      state: string;
      error: string;
      attempts: number;
    }[]
  >
>({});
type Availability = Record<string, boolean | number | string[]> & {
  id: number;
  failed: string[];
};
const readiness = ref<Availability[]>([]);
const breakdown = computed(() =>
  keys[mode.value].map((key) => {
    const available = readiness.value.filter((r) => r[key]).length;
    const errors = readiness.value.filter((r) => r.failed.includes(key)).length;
    return {
      key,
      available,
      errors,
      missing: readiness.value.length - available - errors,
    };
  }),
);
const incomplete = computed(() =>
  readiness.value.filter((r) => keys[mode.value].some((k) => !r[k])),
);
const failed = computed(() =>
  incomplete.value.filter((r) =>
    r.failed.some((k) => keys[mode.value].includes(k)),
  ),
);
const titles = ref(new Map<number, string>());
const ready = computed(
  () =>
    readiness.value.filter((r) => keys[mode.value].every((k) => r[k])).length,
);
const progress = computed(() =>
  data.value?.batches.map((b) => b.id + b.remaining + b.state).join(),
);
const lastSuccess = computed(() =>
  data.value?.cycles.find((c) =>
    ["Queued", "Resumed", "No eligible work"].includes(c.outcome),
  ),
);
const categories = ref<{ id: number; title: string }[]>([]);
let generation = 0;
async function ids() {
  if (scope.value === "selected") return [...chosen.value];
  const tracks =
    scope.value === "queue" ? props.queue : await props.collect(scope.value);
  titles.value = new Map(tracks.map((t) => [t.id, t.title ?? ""]));
  return tracks.map((r) => r.id);
}
async function inspect() {
  const token = ++generation;
  readiness.value = [];
  if (!data.value?.bilingual || !dialog.value?.open || tab.value !== "Overview")
    return;
  try {
    const selection = await ids();
    if (!selection.length) return;
    const result = await props.api<Availability[]>("preparation/report", {
      ids: selection,
    });
    if (token === generation) readiness.value = result;
  } catch (e) {
    if (token === generation) error.value = (e as Error).message;
  }
}
watch([scope, chosen, tab, progress], inspect, { deep: true });
async function loadDetails(id: string) {
  details.value[id] = await props.api("preparation/" + id + "/details");
}
const mb = (n: number) => (n / 1e6).toFixed(1) + " MB";
let disposed = false;
let timer = 0,
  last = "";
async function refresh() {
  clearTimeout(timer);
  try {
    const s = await props.api<Summary>("preparation");
    data.value = s;
    plan.value ??= structuredClone(s.schedule);
    if (s.bilingual && dialog.value?.open && tab.value === "Batches")
      for (const id of Object.keys(details.value))
        if (s.batches.some((b) => b.id === id)) await loadDetails(id);
    const progress = s.batches.map((b) => b.id + b.remaining + b.state).join();
    if (progress !== last) {
      last = progress;
      emit("update");
    }
  } catch (e) {
    error.value = (e as Error).message;
  } finally {
    if (
      !disposed &&
      (dialog.value?.open ||
        data.value?.batches.some((b) => b.state === "running"))
    )
      timer = window.setTimeout(refresh, 950);
  }
}
function show() {
  error.value = "";
  plan.value = undefined;
  tab.value = "Overview";
  details.value = {};
  data.value = undefined;
  readiness.value = [];
  void props
    .api<{ id: number; title: string }[]>("categories")
    .then((rows) => {
      if (Array.isArray(rows)) categories.value = rows;
    })
    .catch(() => {
      categories.value = [];
    });
  chosen.value = props.selected ? [props.selected] : [];
  dialog.value?.showModal();
  void refresh();
  void props
    .api<{ ready: boolean; device: string; gpu?: string }>("audio/system")
    .then(
      (h) =>
        (device.value = h.ready ? h.gpu || h.device : "Kokoro unavailable"),
    )
    .catch(() => (device.value = "Health unknown"));
}
async function act(fn: () => Promise<unknown>) {
  if (busy.value) return;
  busy.value = true;
  error.value = "";
  try {
    await fn();
    await refresh();
  } catch (e) {
    error.value = (e as Error).message;
  } finally {
    busy.value = false;
  }
}
function start(force: boolean) {
  void act(async () => {
    const selection = await ids();
    if (!selection.length) throw Error("Choose at least one article.");
    const bilingual = data.value?.bilingual;
    const target = bilingual ? replace.value : "english";
    if (
      force &&
      !confirm(
        "Regenerate " +
          replacements[target] +
          " for " +
          selection.length +
          " articles? Existing versions will be replaced only after success. " +
          (target === "translation"
            ? "New translations need matching Mandarin audio."
            : ""),
      )
    )
      return;
    await props.api("preparation", {
      ids: selection,
      force,
      confirmed: force ? selection.length : 0,
      mode: force
        ? target === "both"
          ? "mandarin"
          : target
        : bilingual
          ? mode.value
          : "english",
      replacement: force ? target : null,
    });
    if (bilingual) tab.value = "Batches";
  });
}
function control(b: Batch, op: string) {
  if (
    b.force &&
    ["resume", "retry"].includes(op) &&
    !confirm(
      "Continue replacing recordings with current settings for " +
        (b.remaining + (op === "retry" ? b.failed : 0)) +
        " articles?",
    )
  )
    return;
  void act(() => props.api("preparation/" + b.id + "/" + op, {}));
}
onUnmounted(() => {
  disposed = true;
  clearTimeout(timer);
});
defineExpose({ show, opened: () => dialog.value?.open });
</script>
<template>
  <dialog ref="dialog" aria-label="Prepare audio" class="prep">
    <header>
      <h2>{{ data?.bilingual ? "Prepare articles" : "Prepare audio" }}</h2>
      <button @click="dialog?.close()">Close</button>
    </header>
    <p>
      {{ sample ? "Sample library" : "Live library" }}
      <span v-if="data">
        · {{ (data.cache.bytes / 1e6).toFixed(1) }} MB of
        {{ data.cache.limit / 1e9 }} GB</span
      >
    </p>
    <nav v-if="data?.bilingual" aria-label="Preparation views" class="actions">
      <button
        v-for="t in tabs"
        :key="t"
        :aria-pressed="tab === t"
        @click="tab = t"
      >
        {{ t }}
      </button>
    </nav>
    <p v-if="error" role="alert">{{ error }}</p>
    <StudioStatus
      v-if="tab === 'System status' && data"
      :api="api"
      :summary="data"
      :sample="sample"
    />
    <div v-if="tab === 'Overview'">
      <div class="filters">
        <label
          >Articles
          <select v-model="scope">
            <option value="all">All matching</option>
            <option value="loaded">Loaded articles</option>
            <option value="focused" :disabled="!selected">
              From focused article
            </option>
            <option value="queue">Listening queue</option>
            <option value="selected">Select articles</option>
          </select></label
        >

        <label v-if="data?.bilingual"
          >Profile<select v-model="mode">
            <option v-for="(label, k) in profiles" :key="k" :value="k">
              {{ label }}
            </option>
          </select></label
        >
      </div>
      <div v-if="scope === 'selected'" class="choices">
        <label v-for="i in items" :key="i.id"
          ><input type="checkbox" v-model="chosen" :value="i.id" />
          {{ i.title }}</label
        >
      </div>
      <template v-if="data?.bilingual">
        <div class="readiness">
          <strong>{{ ready }} of {{ readiness.length }} prepared</strong>
          <span class="remaining">
            {{ incomplete.length - failed.length }} missing ·
            {{ failed.length }} failed</span
          >
          <div v-for="asset in breakdown" :key="asset.key" class="meter">
            <span
              >{{ names[asset.key]
              }}<small v-if="asset.errors || asset.missing" class="counts"
                >{{ asset.missing }} missing · {{ asset.errors }} failed</small
              ></span
            ><progress
              :max="readiness.length || 1"
              :value="asset.available"
            /><span>{{ asset.available }} / {{ readiness.length }}</span>
          </div>
        </div>
        <details v-if="incomplete.length">
          <summary>
            Inspect unavailable articles ({{ incomplete.length }})
          </summary>
          <div class="choices">
            <p v-for="row in incomplete" :key="row.id">
              {{
                titles.get(row.id) ||
                items.find((i) => i.id === row.id)?.title ||
                "Article " + row.id
              }}
              <br /><small>{{
                keys[mode]
                  .filter((k) => !row[k])
                  .map(
                    (k) =>
                      names[k] +
                      (row.failed.includes(k) ? " failed" : " missing"),
                  )
                  .join(" · ")
              }}</small>
            </p>
          </div>
          <button
            v-if="failed.length"
            :disabled="busy"
            @click="
              act(() =>
                api('preparation', { ids: failed.map((r) => r.id), mode }),
              )
            "
          >
            Retry missing assets on failed articles
          </button>
        </details>
      </template>
      <p>
        Prepare missing keeps existing recordings and translations. Playback
        stays under your control.
      </p>
      <div class="actions">
        <button class="primary" :disabled="busy" @click="start(false)">
          Prepare missing
        </button>
      </div>
      <div class="actions replacements">
        <label v-if="data?.bilingual"
          >Replace<select v-model="replace">
            <option v-for="(label, k) in replacements" :key="k" :value="k">
              {{ label }}
            </option>
          </select></label
        >
        <button :disabled="busy" @click="start(true)">Batch regenerate…</button>
      </div>
    </div>
    <div v-if="tab === 'Batches' || !data?.bilingual">
      <p v-if="!data?.batches.length">No batches yet.</p>
      <section v-for="b in data?.batches" :key="b.id">
        <strong
          >{{
            b.priority === 4 ? "Scheduled" : b.force ? "Regenerate" : "Prepare"
          }}
          · {{ b.state }}</strong
        >
        · {{ new Date(b.created * 1000).toLocaleString() }}
        <p v-if="b.mode">
          {{ b.replacement ? replacements[b.replacement] : profiles[b.mode] }} ·
          {{
            b.failed && b.state === "done"
              ? b.failed === b.total
                ? "Failed"
                : "Partially completed"
              : b.total + " articles"
          }}
        </p>
        <progress :value="b.total - b.remaining" :max="b.total" />
        <p>
          {{ b.ready }} generated · {{ b.cached }} cached ·
          {{ b.failed }} failed · {{ b.remaining }} remaining
          <span v-if="b.eta !== null"> · ~{{ b.eta }} s</span>
        </p>
        <div v-for="a in b.assets" :key="a.asset">
          {{ names[a.asset] }} · {{ a.completed }} / {{ a.total }} ·
          {{ a.hits }} cached · {{ a.failed }} failed · {{ a.retries }} retries
        </div>
        <details
          v-if="b.assets"
          @toggle="
            ($event.target as HTMLDetailsElement).open
              ? act(() => loadDetails(b.id))
              : delete details[b.id]
          "
        >
          <summary>Article details</summary>
          <div class="choices">
            <p v-for="r in details[b.id]" :key="r.article + r.asset">
              {{
                items.find((i) => i.id === r.article)?.title || "#" + r.article
              }}
              · {{ names[r.asset] }} · {{ r.state }} {{ r.error }}
            </p>
          </div>
        </details>
        <p v-if="b.reason || b.error">{{ b.reason }} {{ b.error }}</p>
        <div class="actions">
          <button v-if="b.state === 'running'" @click="control(b, 'pause')">
            Pause
          </button>
          <button
            v-if="b.state === 'paused' && b.remaining"
            @click="control(b, 'resume')"
          >
            Resume
          </button>
          <button
            v-if="['running', 'paused'].includes(b.state)"
            @click="control(b, 'cancel')"
          >
            Cancel
          </button>
          <button
            v-if="b.failed && ['done', 'paused'].includes(b.state)"
            @click="control(b, 'retry')"
          >
            Retry failed
          </button>
        </div>
      </section>
    </div>
    <details
      v-if="plan && (!data?.bilingual || tab === 'Schedule')"
      :open="data?.bilingual"
    >
      <summary>
        Scheduled preparation · {{ data?.armed ? "active" : "off" }}
      </summary>
      <form
        @submit.prevent="act(() => api('preparation/schedule', plan, 'PUT'))"
      >
        <label
          ><input type="checkbox" v-model="plan.enabled" /> Enable scheduled
          preparation</label
        >
        <template v-if="data?.bilingual">
          <label v-if="data.persistent"
            ><input type="checkbox" v-model="plan.persistent" /> Continue after
            logout and backend restart</label
          >
          <label
            >Scheduled profile<select v-model="plan.mode">
              <option v-for="(label, k) in profiles" :key="k" :value="k">
                {{ label }}
              </option>
            </select></label
          >
          <label
            >Maximum age (days)<input
              type="number"
              min="1"
              max="3650"
              placeholder="Any age"
              :value="plan.days"
              @input="
                plan.days =
                  Number(($event.target as HTMLInputElement).value) || null
              "
          /></label>
          <label
            ><input
              type="checkbox"
              :checked="plan.start !== null"
              @change="
                plan.start = plan.start === null ? 0 : null;
                plan.end = plan.start === null ? null : 6;
              "
            />
            Limit hours (Reader computer time)</label
          >
          <div v-if="plan.start !== null" class="actions">
            <label
              >Start hour<input
                v-model.number="plan.start"
                type="number"
                min="0"
                max="23"
                required
            /></label>
            <label
              >End hour<input
                v-model.number="plan.end"
                type="number"
                min="0"
                max="23"
                required
            /></label>
          </div>
        </template>
        <label
          >Scope
          <select v-model="plan.view">
            <option value="unread">Unread</option>
            <option value="starred">Starred</option>
            <option value="union">Unread or starred</option>
          </select></label
        >
        <fieldset v-if="categories.length && data?.bilingual && !plan.category">
          <legend>Categories · leave blank for all</legend>
          <label v-for="c in categories" :key="c.id"
            ><input v-model="plan.categories" type="checkbox" :value="c.id" />
            {{ c.title }}</label
          >
        </fieldset>
        <label v-else
          ><input
            type="checkbox"
            :checked="!!plan.category"
            :disabled="!category && !plan.category"
            @change="plan.category = plan.category ? undefined : category"
          />
          Restrict to category
          {{ plan.category || category || "(select one first)" }}</label
        >
        <label
          >Minutes
          <input
            required
            type="number"
            min="5"
            max="1440"
            v-model.number="plan.minutes"
        /></label>
        <label
          >Per cycle
          <input
            required
            type="number"
            min="1"
            max="50"
            v-model.number="plan.cycle"
        /></label>
        <label
          >Daily limit
          <input
            required
            type="number"
            min="1"
            max="500"
            v-model.number="plan.daily"
        /></label>
        <p v-if="data?.bilingual">
          Times follow the Reader computer’s clock. Run now uses the saved
          filters and daily limit, even outside scheduled hours.
        </p>
        <button class="primary" :disabled="busy">Save schedule</button>
        <button
          type="button"
          :disabled="
            busy ||
            !data?.armed ||
            JSON.stringify(plan) !== JSON.stringify(data.schedule)
          "
          @click="act(() => api('preparation/run', {}))"
        >
          Run now
        </button>
        <span v-if="data?.armed"
          >Next check {{ new Date(data.due * 1000).toLocaleTimeString() }}</span
        >
      </form>
      <p v-if="lastSuccess">
        Last successful check
        {{ new Date(lastSuccess.started * 1000).toLocaleString() }}
      </p>
      <p v-for="c in data?.cycles" :key="c.started">
        {{ new Date(c.started * 1000).toLocaleString() }} · {{ c.outcome }} ·
        {{ c.selected }} selected
      </p>
    </details>
    <details>
      <summary>Local performance</summary>
      <p v-if="device">{{ device }}</p>
      <template v-if="data?.storage">
        <p v-for="(label, k) in names" :key="k">
          {{ label }} · {{ data.storage[k + "Count"] }} ·
          {{ mb(data.storage[k]) }}
        </p>
        <p>
          {{ mb(data.storage.free) }} free ·
          {{ mb(data.storage.protected) }} protected ·
          {{ mb(data.storage.reclaimable) }} reclaimable
        </p>
      </template>
      <p v-for="(m, name) in data?.metrics" :key="name">
        {{ name }} · median {{ m.median }} ms · p95 {{ m.p95 }} ms
      </p>
    </details>
  </dialog>
</template>
<style scoped>
.counts {
  display: block;
  font-size: 0.75rem;
  opacity: 0.85;
}
.prep {
  border: 1px solid #394653;
  border-radius: 1rem;
  background: #1b222b;
  color: #e5eaf0;
}
.prep header h2 {
  font-size: 1.35rem;
  font-weight: 650;
  letter-spacing: -0.02em;
}
.prep header + p,
.prep p {
  color: #b7c5d5;
  font-size: 0.9rem;
}
.prep p[role="alert"] {
  color: #ffc89f;
}
.filters {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(12rem, 1fr));
  gap: 0.75rem;
  margin: 0.75rem 0;
}
.filters select,
.replacements select {
  display: block;
  width: 100%;
  margin-top: 0.3rem;
}
.replacements {
  border-top: 1px solid #394653;
  margin-top: 1rem;
  align-items: flex-end !important;
  padding-top: 0.75rem;
}
.replacements label {
  flex: 1 1 12rem;
  margin: 0;
}
.remaining {
  color: #9fb4ca;
  float: right;
  font-size: 0.85rem;
}
.prep select,
.prep input[type="number"] {
  background: #121a24;
}
.prep form label:has(input[type="number"]),
.prep form label:has(select) {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.6rem;
}
.prep form input[type="number"] {
  width: 7rem;
}
.prep .primary {
  background: #8bbcf5;
  color: #0b1926;
  font-weight: 600;
}
.prep button:disabled {
  opacity: 0.5;
}
.prep button:hover:enabled {
  border-color: #9acdfb;
}
.prep button:focus-visible,
.prep select:focus-visible {
  outline: 2px solid #8bbcf5;
  outline-offset: 2px;
}
.prep form fieldset {
  border: 1px solid #394653;
  padding: 0.4rem 0.8rem;
  border-radius: 0.5rem;
}
.prep form fieldset label {
  display: inline-block;
  margin: 0.4rem 0.75rem 0.4rem 0;
}
.prep nav.actions {
  min-height: 0;
  border: 0;
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 0.25rem;
}
.prep nav.actions button {
  justify-content: center !important;
  padding: 0.45rem 0.1rem;
}
@media (max-width: 460px) {
  .prep {
    padding: 0.9rem !important;
  }
  .prep nav.actions button {
    font-size: 0.85rem;
  }
  .remaining {
    display: block;
    float: none;
  }
  .filters {
    gap: 0;
  }
  .filters label {
    margin: 0.3rem 0;
  }
}

nav.actions {
  position: static;
  background: transparent;
  padding: 0;
  width: auto;
}
nav button[aria-pressed="true"] {
  background: #263d57;
  color: #b4dbff;
  border-color: #83b8ef;
}
.readiness {
  padding: 1rem;
  background: #131b24;
  border-radius: 0.6rem;
}
.meter {
  display: grid;
  grid-template-columns: minmax(6em, 1fr) 2fr auto;
  gap: 0.6rem;
  align-items: center;
  font-size: 0.9rem;
  margin-top: 0.6rem;
}
.meter progress {
  width: 100%;
  min-width: 0;
  accent-color: #80daca;
}
.prep select {
  max-width: 100%;
}

.prep {
  width: min(94vw, 38rem);
  max-height: 85dvh;
  overflow: auto;
  padding: 1.3rem;
  margin: auto;
}
header,
.actions {
  display: flex;
  align-items: center;
  gap: 0.6rem;
  flex-wrap: wrap;
}
header {
  justify-content: space-between;
  position: static;
  height: auto;
  padding: 0;
}
p,
label {
  display: block;
  margin: 0.7rem 0;
}
section,
details {
  border-top: 1px solid #64748b66;
  padding: 0.8rem 0;
  margin-top: 0.7rem;
}
progress {
  display: block;
  width: 100%;
  accent-color: #60a5fa;
  margin-top: 0.5rem;
}
button,
select,
input[type="number"] {
  width: auto;
  padding: 0.45rem 0.7rem;
  border: 1px solid #64748b77;
  border-radius: 0.4rem;
}
select,
input {
  color: inherit;
  background: inherit;
}
option {
  color: CanvasText;
  background: Canvas;
}
summary {
  cursor: pointer;
}
.choices {
  max-height: 12rem;
  overflow: auto;
}
</style>
