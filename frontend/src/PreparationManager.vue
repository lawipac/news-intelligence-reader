<script setup lang="ts">
import { ref, onUnmounted } from "vue";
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
  created: number;
};
type Summary = {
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
let disposed = false;
let timer = 0,
  last = "";
async function refresh() {
  clearTimeout(timer);
  try {
    const s = await props.api<Summary>("preparation");
    data.value = s;
    plan.value ??= { ...s.schedule };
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
    const ids =
      scope.value === "selected"
        ? chosen.value
        : (scope.value === "queue"
            ? props.queue
            : await props.collect(scope.value)
          ).map((r) => r.id);
    if (!ids.length) throw Error("Choose at least one article.");
    if (
      force &&
      !confirm(
        "Regenerate audio for " +
          ids.length +
          " articles with the current voice settings? Existing recordings will be replaced on success.",
      )
    )
      return;
    await props.api("preparation", {
      ids,
      force,
      confirmed: force ? ids.length : 0,
    });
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
      <h2>Prepare audio</h2>
      <button @click="dialog?.close()">Close</button>
    </header>
    <p>
      {{ sample ? "Sample library" : "Dev library" }} · {{ device }}
      <span v-if="data">
        · {{ (data.cache.bytes / 1e6).toFixed(1) }} MB of
        {{ data.cache.limit / 1e9 }} GB</span
      >
    </p>
    <p v-if="error" role="alert">{{ error }}</p>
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
    <div v-if="scope === 'selected'" class="choices">
      <label v-for="i in items" :key="i.id"
        ><input type="checkbox" v-model="chosen" :value="i.id" />
        {{ i.title }}</label
      >
    </div>
    <p>
      Existing audio keeps its original voice. Preparation never starts
      playback.
    </p>
    <div class="actions">
      <button class="primary" :disabled="busy" @click="start(false)">
        Prepare missing</button
      ><button :disabled="busy" @click="start(true)">Batch regenerate…</button>
    </div>
    <section v-for="b in data?.batches" :key="b.id">
      <strong
        >{{
          b.priority === 4 ? "Scheduled" : b.force ? "Regenerate" : "Prepare"
        }}
        · {{ b.state }}</strong
      >
      · {{ new Date(b.created * 1000).toLocaleString() }}
      <progress :value="b.total - b.remaining" :max="b.total" />
      <p>
        {{ b.ready }} generated · {{ b.cached }} cached · {{ b.failed }} failed
        · {{ b.remaining }} remaining
        <span v-if="b.eta !== null"> · ~{{ b.eta }} s</span>
      </p>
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
    <details v-if="plan">
      <summary>
        Scheduled preparation · {{ data?.armed ? "active" : "off" }}
      </summary>
      <form
        @submit.prevent="act(() => api('preparation/schedule', plan, 'PUT'))"
      >
        <label
          ><input type="checkbox" v-model="plan.enabled" /> Enable for this
          signed-in session</label
        >
        <label
          >Scope
          <select v-model="plan.view">
            <option value="unread">Unread</option>
            <option value="starred">Starred</option>
            <option value="union">Unread or starred</option>
          </select></label
        >
        <label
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
            min="15"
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
        <button :disabled="busy">Save schedule</button>
        <span v-if="data?.armed"
          >Next check {{ new Date(data.due * 1000).toLocaleTimeString() }}</span
        >
      </form>
    </details>
    <details>
      <summary>Local performance</summary>
      <p v-for="(m, name) in data?.metrics" :key="name">
        {{ name }} · median {{ m.median }} ms · p95 {{ m.p95 }} ms
      </p>
    </details>
  </dialog>
</template>
<style scoped>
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
