<script setup lang="ts">
import { ref, watch, onUnmounted, reactive } from "vue";
import { Headphones, X } from "@lucide/vue";
import type { Entry } from "./feed";
type Pref = {
  voice: string;
  mix: string | null;
  weight: number;
  speed: number;
  pause_ms: number;
  enhanced: boolean;
  headline: boolean;
  days: number;
  gb: number;
};
type Stats = { bytes: number; limit: number; count: number };
type System = {
  ready: boolean;
  device: string;
  gpu: string;
  precision: string;
  voices: number;
};
type Job = {
  id: string;
  state: string;
  clip: string;
  previous?: string;
  fallback: boolean;
  offline: boolean;
  error: string;
};
const props = defineProps<{
  items: Entry[];
  api: <T>(path: string, body?: object, method?: string) => Promise<T>;
}>();
const dialog = ref<HTMLDialogElement>(),
  player = ref<HTMLAudioElement>(),
  prefs = ref<Pref>(),
  stats = ref<Stats>(),
  system = ref<System>(),
  voices = ref<string[]>([]);
const status = reactive<Record<number, string>>({}),
  busy = new Set<number>();
const notice = ref(""),
  problem = ref(""),
  active = ref<number>(),
  paused = ref(true),
  previous = ref<{ id: number; clip: string }>();
const speed = ref(Number(localStorage.getItem("reader.rate")) || 1),
  volume = ref(Number(localStorage.getItem("reader.volume") ?? 1));
let serial = 0,
  snapshot = 0,
  closed = false,
  lease = 0,
  recovery = 0;
function playback() {
  if (!player.value) return;
  player.value.playbackRate = speed.value;
  player.value.volume = volume.value;
  localStorage.setItem("reader.rate", String(speed.value));
  localStorage.setItem("reader.volume", String(volume.value));
}
async function refresh() {
  clearTimeout(recovery);
  let pending = false;
  const rev = ++snapshot;
  const ids = props.items.map((i) => i.id);
  for (let i = 0; i < ids.length; i += 100) {
    const states = await props.api<Record<number, string>>("audio/status", {
      ids: ids.slice(i, i + 100),
    });
    if (rev !== snapshot) return;
    for (const [id, state] of Object.entries(states))
      if (!busy.has(+id)) {
        status[+id] = state;
        if (state === "generating") pending = true;
      }
  }
  if (pending && !closed)
    recovery = window.setTimeout(
      () =>
        void refresh().catch(() => {
          for (const id of ids)
            if (!busy.has(id) && status[id] === "generating")
              status[id] = "failed";
        }),
      1500,
    );
}
watch(
  () => props.items.map((i) => [i.id, i.title, i.excerpt]),
  () =>
    void refresh().catch(() => {
      notice.value = "Audio status unavailable";
    }),
  { immediate: true },
);
function stop() {
  serial++;
  clearInterval(lease);
  active.value = undefined;
  previous.value = undefined;
  notice.value = "";
  const a = player.value;
  if (a) {
    a.pause();
    a.removeAttribute("src");
    a.load();
  }
}
onUnmounted(() => {
  clearTimeout(recovery);
  closed = true;
  stop();
});
async function listen(id: number, clip: string) {
  const a = player.value;
  if (!a || closed) return;
  clearInterval(lease);
  active.value = id;
  previous.value = undefined;
  a.src = "/api/audio/" + clip;
  playback();
  lease = window.setInterval(() => {
    void props
      .api("audio/" + clip + "/keep", {})
      .catch(() => clearInterval(lease));
  }, 45000);
  try {
    await a.play();
  } catch {
    notice.value = "Press play to start narration.";
  }
}
function toggle() {
  const a = player.value;
  if (!a || !active.value) return false;
  if (a.paused)
    void a.play().catch(() => (notice.value = "Playback unavailable"));
  else a.pause();
  return true;
}
async function run(id: number, force = false) {
  if (busy.has(id)) return;
  if (
    !force &&
    active.value === id &&
    status[id] !== "outdated" &&
    status[id] !== "failed"
  ) {
    toggle();
    return;
  }
  const ticket = force ? serial : ++serial;
  busy.add(id);
  status[id] = "generating";
  notice.value = force ? "Regenerating…" : "Preparing narration…";
  previous.value = undefined;
  try {
    let job = await props.api<Job>(
      "entries/" + id + "/audio" + (force ? "/regenerate" : ""),
      {},
    );
    let delay = 70;
    while (["queued", "generating"].includes(job.state)) {
      await new Promise((r) => setTimeout(r, delay));
      if (closed) return;
      job = await props.api<Job>("audio/jobs/" + job.id);
      delay = Math.min(1200, delay * 1.5);
    }
    if (job.state !== "ready") {
      if (job.previous) previous.value = { id, clip: job.previous };
      throw Error(job.error);
    }
    status[id] = job.offline ? "offline" : "cached";
    notice.value =
      (force
        ? "Narration regenerated. "
        : job.offline
          ? "Cached audio · freshness unknown. "
          : "") + (job.fallback ? "Headline only." : "");
    if (!force && ticket === serial) await listen(id, job.clip);
  } catch (e) {
    status[id] = "failed";
    notice.value = (e as Error).message;
  } finally {
    busy.delete(id);
  }
}
async function settings() {
  problem.value = "";
  prefs.value = undefined;
  voices.value = [];
  dialog.value?.showModal();
  try {
    prefs.value = await props.api<Pref>("audio/preferences");
    stats.value = await props.api<Stats>("audio/cache");
    system.value = await props.api<System>("audio/system");
    voices.value = await props.api<string[]>("audio/voices");
  } catch (e) {
    problem.value = (e as Error).message;
  }
}
async function save() {
  try {
    await props.api("audio/preferences", prefs.value, "PUT");
    dialog.value?.close();
    await refresh();
  } catch (e) {
    problem.value = (e as Error).message;
  }
}
async function clearCache() {
  if (!confirm("Clear cached audio except protected recordings?")) return;
  try {
    stats.value = await props.api<Stats>("audio/cache", {}, "DELETE");
    await refresh();
  } catch (e) {
    problem.value = (e as Error).message;
  }
}
defineExpose({
  run,
  status,
  active,
  paused,
  toggle,
  stop,
  opened: () => dialog.value?.open,
});
</script>
<template>
  <button title="Audio settings" aria-label="Audio settings" @click="settings">
    <Headphones />
  </button>
  <Teleport to="body">
    <dialog ref="dialog" class="audio-options" aria-label="Audio settings">
      <div class="flex justify-between">
        <h2>Audio settings</h2>
        <button aria-label="Close audio settings" @click="dialog?.close()">
          <X />
        </button>
      </div>
      <p v-if="system" class="meta">
        {{
          system.ready
            ? "Kokoro · " +
              (system.gpu || system.device) +
              " · " +
              system.precision +
              " · " +
              system.voices +
              " voices"
            : "Kokoro unavailable"
        }}
        · WAV 24 kHz
      </p>
      <p role="alert" v-if="problem">{{ problem }}</p>
      <form v-if="prefs" @submit.prevent="save">
        <label
          >Voice<select v-model="prefs.voice" @change="prefs.mix = null">
            <option v-for="v in voices" :key="v">{{ v }}</option>
          </select></label
        >
        <label
          >Blend<select v-model="prefs.mix">
            <option :value="null">None</option>
            <option
              v-for="v in voices.filter(
                (v) => v[0] === prefs?.voice[0] && v !== prefs?.voice,
              )"
              :key="v"
            >
              {{ v }}
            </option>
          </select></label
        >
        <label v-if="prefs.mix"
          >Blend weight {{ Math.round(prefs.weight * 100) }}%<input
            type="range"
            min="0"
            max="1"
            step=".05"
            v-model.number="prefs.weight"
        /></label>
        <label
          >Synthesis speed<input
            type="number"
            required
            min=".65"
            max="1.4"
            step=".01"
            v-model.number="prefs.speed"
        /></label>
        <label
          >Paragraph pause (ms)<input
            type="number"
            required
            min="0"
            max="1500"
            v-model.number="prefs.pause_ms"
        /></label>
        <label
          >Enhanced narration<input type="checkbox" v-model="prefs.enhanced"
        /></label>
        <label
          >Headline only<input type="checkbox" v-model="prefs.headline"
        /></label>
        <label
          >Playback speed<select v-model.number="speed" @change="playback">
            <option
              v-for="n in [0.75, 0.85, 0.9, 0.95, 1, 1.1, 1.25, 1.5, 1.75, 2]"
              :key="n"
              :value="n"
            >
              {{ n }}×
            </option>
          </select></label
        >
        <label
          >Volume<input
            type="range"
            min="0"
            max="1"
            step=".01"
            v-model.number="volume"
            @input="playback"
        /></label>
        <label
          >Storage limit (GB)<input
            type="number"
            required
            min="1"
            max="100"
            v-model.number="prefs.gb"
        /></label>
        <label
          >Retention (days)<input
            type="number"
            required
            min="1"
            max="365"
            v-model.number="prefs.days"
        /></label>
        <p v-if="stats" class="meta">
          {{ stats.count }} files · {{ (stats.bytes / 1e6).toFixed(2) }} MB ·
          playing and recently accessed recordings protected
        </p>
        <div class="flex justify-between">
          <button type="button" @click="clearCache">Clear cache</button
          ><button :disabled="!voices.length">Save preferences</button>
        </div>
      </form>
    </dialog>
    <div class="voice-bar" v-show="active || notice">
      <span role="status">{{ notice }}</span><button
        v-if="previous"
        @click="listen(previous.id, previous.clip)"
      >
        Play previous version
      </button>
      <audio
        ref="player"
        v-show="active"
        controls
        aria-label="Article narration"
        @play="
          paused = false;
          playback();
        "
        @pause="paused = true"
        @ended="stop"
        @error="active && (notice = 'Playback failed. Regenerate narration.')"
      ></audio>
      <button @click="stop" aria-label="Stop narration"><X /></button>
    </div>
  </Teleport>
</template>
<style>
.audio-options {
  width: min(94vw, 480px);
  padding: 22px;
  max-height: 90dvh;
  overflow: auto;
}
.audio-options label {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  margin: 12px 0;
}
.audio-options input:not([type="checkbox"]),
.audio-options select {
  width: 46%;
  background: #243346;
  color: #fff;
  padding: 6px;
  border-radius: 5px;
}
.voice-bar {
  position: fixed;
  bottom: 10px;
  left: 50%;
  transform: translateX(-50%);
  width: max-content;
  max-width: 96vw;
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 6px;
  background: #243346;
  padding: 8px;
  border-radius: 12px;
  z-index: 30;
  box-shadow: 0 3px 16px #0006;
}
.voice-bar audio {
  max-width: 72vw;
}
body:has(.voice-bar audio[src]) {
  padding-bottom: 110px;
}
.tools button.cached {
  color: #83daba;
}
.tools button.outdated,
.tools button.failed,
.tools button.offline {
  color: #f5c579;
}
.article-meta:has(.voice-action) {
  flex-wrap: wrap;
}
.article-meta .tools:has(.voice-action) {
  margin-left: auto;
  flex-wrap: wrap;
  max-width: 100%;
}
@media (max-width: 540px) {
  .tools:has(.voice-action) button,
  .tools:has(.voice-action) a {
    width: 38px;
  }
  header:has([aria-label="Audio settings"]) {
    flex-wrap: wrap;
  }
}
</style>
