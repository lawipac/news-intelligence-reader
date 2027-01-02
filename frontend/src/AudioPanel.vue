<script setup lang="ts">
import {
  deviceHeaders,
  multi,
  playbackReview,
  prefs as readerPrefs,
} from "./account";
import { modes, tracks } from "./useListeningQueue";
import PreparationManager from "./PreparationManager.vue";
import { ref, watch } from "vue";
import {
  Headphones,
  X,
  Play,
  Pause,
  SkipBack,
  SkipForward,
  Square,
  ListMusic,
  LocateFixed,
  Trash2,
} from "@lucide/vue";
import { useAudioPlayer, clock } from "./useAudioPlayer";
import type { Inputs } from "./useNarration";
const props = defineProps<Inputs & { sample: boolean }>();
const emit = defineEmits<{ prepared: [] }>();
const managerRef = ref<InstanceType<typeof PreparationManager>>();
const {
  q,
  shown,
  listeningMode,
  n,
  active,
  paused,
  player,
  duration,
  phase,
  rate,
  zhSpeed,
  order,
  languageStep,
  strict,
  gap,
  speed,
  volume,
  follow,
  preparing,
  collecting,
  proposal,
  run,
  start,
  toggle,
  step,
  jump,
  all,
  replace,
  append,
  add,
  remove,
  stop,
  clear,
  locate,
  seek,
  replay,
  retry,
  playback,
  changed,
} = useAudioPlayer(props);
const dialog = ref<HTMLDialogElement>(),
  choice = ref<HTMLDialogElement>(),
  prefs = ref<Pref>(),
  stats = ref<Stats>(),
  system = ref<System>(),
  voices = ref<string[]>([]);
const problem = ref("");

watch(proposal, (v) => {
  if (v) choice.value?.showModal();
  else choice.value?.close();
});
function trackLabel(id: number, lang: "en" | "zh") {
  const title = lang === "en" ? "EN" : "中文";
  const status = (lang === "en" ? n.status : n.zhStatus)[id];
  const mark =
    ({ cached: "●", failed: "!", generating: "…" } as Record<string, string>)[
      status
    ] ?? "–";
  if (id === active.value && lang === q.language)
    return title + (paused.value ? " Ⅱ" : " ▶");
  if (status !== "failed" && id === q.current && q.done.includes(lang))
    return title + " ✓";
  return title + " " + mark;
}
function drawer() {
  q.drawer = !q.drawer;
}
function dismiss() {
  if (q.drawer) q.drawer = false;
  else if (active.value || phase.value === "between" || collecting.value)
    stop();
  else return false;
  return true;
}
function trim() {
  q.rows = q.rows.filter((r) => r.state !== "played" || r.id === q.current);
  q.persist();
}
function shortcut(key: string, shift: boolean) {
  if (key === "escape") return dismiss();
  if (shift && key === " ") void all();
  else if (shift && key === "x" && q.rows.length) clear();
  else if (shift && key === "j" && q.current) step(1);
  else if (shift && key === "k" && q.current) step(-1);
  else if (key === "q" && shift && props.selected) add(props.selected);
  else if (key === "q") drawer();
  else if (key === "l" && q.current) locate();
  else if (active.value && ["arrowleft", "arrowright"].includes(key))
    seek(q.position + (key === "arrowleft" ? -5 : 5));
  else return false;
  return true;
}
type Pref = {
  zh_provider: string;
  zh_voice: string;
  zh_speed: number;
  zh_normalize: boolean;
  gap_ms: number;
  queue_limit: number;
  reverse: boolean;
  voice: string;
  mix: string | null;
  weight: number;
  speed: number;
  pause_ms: number;
  enhanced: boolean;
  headline: boolean;
  lookahead: number;
  gb: number;
};
type Stats = { bytes: number; limit: number; count: number };
type Diagnostics = {
  api_version: number;
  free_bytes: number | null;
  voice: string;
  mix?: string;
  active_batches: number;
  pending: number;
  metrics: Record<string, { median: number; p95: number }>;
  cache: Stats;
};
const zhSystem = ref<{
  ready: boolean;
  voices?: Record<string, string[]>;
  device?: string;
}>();
const storage = ref<Record<string, number>>();
const audition = ref(new Audio());
let previewUrl = "";
async function previewVoice() {
  try {
    if (!prefs.value || (active.value && !paused.value))
      throw Error("Pause playback before previewing.");
    problem.value = "Preparing voice preview…";
    const r = await fetch("/api/mandarin/preview", {
      method: "POST",
      headers: {
        "X-Reader": "1",
        ...deviceHeaders(),
        "Content-Type": "application/json",
      },
      body: JSON.stringify(prefs.value),
      signal: AbortSignal.timeout(95000),
    });
    if (!r.ok) throw Error("Voice preview unavailable");
    const blob = await r.blob();
    if (!dialog.value?.open || !audition.value) return;
    URL.revokeObjectURL(previewUrl);
    audition.value.src = previewUrl = URL.createObjectURL(blob);
    audition.value.volume = volume.value;
    problem.value = "";
    await audition.value.play();
  } catch (e) {
    problem.value = (e as Error).message;
  }
}
const diagnostics = ref<Diagnostics>();
type System = {
  ready: boolean;
  device: string;
  gpu: string;
  precision: string;
  voices: number;
};
const section = ref("Playback");
const opacityKey = "reader.barOpacity";
function savedOpacity() {
  const value = Number(readerPrefs.getItem(opacityKey) ?? 25);
  return Number.isInteger(value) && value >= 0 && value <= 100 ? value : 25;
}
const barOpacity = ref(savedOpacity());
function closeSettings() {
  audition.value?.pause();
  barOpacity.value = savedOpacity();
}
async function settings() {
  section.value = "Playback";
  problem.value = "";
  prefs.value = undefined;
  diagnostics.value = undefined;
  system.value = undefined;
  stats.value = undefined;
  voices.value = [];
  dialog.value?.showModal();
  try {
    prefs.value = await props.api<Pref>("audio/preferences");
    diagnostics.value = await props.api<Diagnostics>("audio/diagnostics");
    stats.value = diagnostics.value.cache;
    if (props.mandarin) {
      storage.value = await props.api("mandarin/storage");
      zhSystem.value = await props.api("mandarin/system");
    }
    system.value = await props.api<System>("audio/system");
    if (system.value.ready)
      voices.value = await props.api<string[]>("audio/voices");
    else
      problem.value = "Kokoro unavailable. Cached recordings can still play.";
  } catch (e) {
    problem.value = (e as Error).message;
  }
}
async function save() {
  try {
    await props.api("audio/preferences", prefs.value, "PUT");
    if (barOpacity.value !== savedOpacity())
      readerPrefs.setItem(opacityKey, String(barOpacity.value));
    if (prefs.value) {
      q.lookahead = prefs.value.lookahead;
      q.gap = prefs.value.gap_ms;
      q.reverse = prefs.value.reverse;
      q.limit = prefs.value.queue_limit;
    }
    dialog.value?.close();
    changed();
  } catch (e) {
    problem.value = (e as Error).message;
  }
}
async function clearCache(language = "") {
  if (!confirm("Clear cached audio except protected recordings?")) return;
  try {
    stats.value = await props.api<Stats>(
      "audio/cache" + (language ? "?language=" + language : ""),
      {},
      "DELETE",
    );
    if (props.mandarin) storage.value = await props.api("mandarin/storage");
    changed();
  } catch (e) {
    problem.value = (e as Error).message;
  }
}
defineExpose({
  listeningMode,
  q,
  modes,
  languageStep,
  mandarin: props.mandarin,
  zhDetails: n.zhDetails,
  zhStatus: n.zhStatus,
  queueIds: () => q.rows.map((r) => r.id),
  manager: () => managerRef.value?.show(),
  phase,
  run,
  status: n.status,
  details: n.details,
  active,
  paused,
  toggle,
  stop,
  all,
  add,
  drawer,
  shortcut,
  preparing,
  collecting,
  opened: () =>
    managerRef.value?.opened() || dialog.value?.open || choice.value?.open,
});
</script>
<template>
  <button title="Audio settings" aria-label="Audio settings" @click="settings">
    <Headphones />
  </button>
  <Teleport to="body"
    ><PreparationManager
      :sample="sample"
      ref="managerRef"
      :api="api"
      :collect="q.collect"
      :queue="q.rows"
      :items="items"
      :category="category"
      :selected="selected"
      @update="
        n.refresh();
        emit('prepared');
      "
    />
    <dialog
      @close="closeSettings"
      ref="dialog"
      class="audio-options"
      aria-label="Audio settings"
    >
      <div class="flex justify-between">
        <h2>Audio settings</h2>
        <button aria-label="Close audio settings" @click="dialog?.close()">
          <X />
        </button>
      </div>
      <p v-if="system?.ready" class="meta">
        Kokoro · {{ system.gpu || system.device }} · {{ system.precision }} ·
        {{ system.voices }} voices · WAV 24 kHz
      </p>
      <details v-if="diagnostics" class="meta">
        <summary>Audio diagnostics</summary>
        <p>Reader API v{{ diagnostics.api_version }} · Compatible</p>
        <p>
          Saved voice · {{ diagnostics.voice
          }}{{ diagnostics.mix ? " + " + diagnostics.mix : "" }}
        </p>
        <p v-if="stats">
          {{ stats.count }} recordings · {{ (stats.bytes / 1e6).toFixed(1) }} MB
          of {{ stats.limit / 1e9 }} GB
        </p>
        <p>
          Free disk ·
          {{
            diagnostics.free_bytes === null
              ? "Unavailable"
              : (diagnostics.free_bytes / 1e9).toFixed(1) + " GB"
          }}
        </p>
        <p>
          {{ diagnostics.active_batches }} active batches ·
          {{ diagnostics.pending }} pending audio jobs
        </p>
        <p
          v-for="(label, key) in { synthesis: 'Synthesis', hit: 'Cache hit' }"
          :key="key"
        >
          {{ label }} ·
          {{
            diagnostics.metrics[key]
              ? "median " +
                diagnostics.metrics[key].median +
                " ms · p95 " +
                diagnostics.metrics[key].p95 +
                " ms"
              : "No measurements yet"
          }}
        </p>
        <small>Snapshot when settings opened</small>
      </details>
      <p role="alert" v-if="problem">{{ problem }}</p>
      <form v-if="prefs" @submit.prevent="save">
        <template v-if="mandarin">
          <div role="group" class="audio-tabs" aria-label="Audio sections">
            <button
              type="button"
              v-for="name in [
                'Playback',
                'English',
                'Mandarin',
                'Queue',
                'Storage',
              ]"
              :key="name"
              :aria-pressed="section === name"
              @click="section = name"
            >
              {{ name }}
            </button>
          </div>
        </template>
        <div v-show="!mandarin || section === 'English'">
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
        </div>
        <div v-if="mandarin" v-show="section === 'Mandarin'">
          <h3>
            Mandarin · {{ zhSystem?.ready ? zhSystem.device : "Offline" }}
          </h3>
          <label
            >Mandarin provider<select
              v-model="prefs.zh_provider"
              :disabled="!zhSystem?.ready"
              @change="
                prefs.zh_voice =
                  prefs.zh_provider === 'default'
                    ? 'ZH'
                    : prefs.zh_provider === 'ko'
                      ? 'zm_yunyang'
                      : 'Serena';
                prefs.zh_speed = 1;
              "
            >
              <option value="default">MeloTTS · Yunyang fallback</option>
              <option value="ko">Kokoro</option>
              <option value="17">Qwen 1.7B</option>
              <option value="06">Qwen 0.6B</option>
            </select></label
          >
          <label
            >Mandarin voice<select
              :disabled="!zhSystem?.ready"
              v-model="prefs.zh_voice"
            >
              <option
                v-for="voice in zhSystem?.voices?.[prefs.zh_provider] ?? [
                  prefs.zh_voice,
                ]"
                :key="voice"
              >
                {{ voice }}
              </option>
            </select></label
          >
          <p class="meta" v-if="!['ko', 'default'].includes(prefs.zh_provider)">
            Experimental · Slower than real time
          </p>
          <label v-else
            >Mandarin synthesis speed<input
              type="number"
              required
              min=".75"
              max="1.25"
              step=".05"
              v-model.number="prefs.zh_speed"
          /></label>
          <label
            >Normalize pronunciation<input
              type="checkbox"
              v-model="prefs.zh_normalize"
          /></label>
          <label
            >Mandarin playback speed<select
              v-model.number="zhSpeed"
              @change="playback"
            >
              <option
                v-for="r in [0.75, 0.85, 0.9, 0.95, 1, 1.1, 1.25, 1.5, 1.75, 2]"
                :key="r"
                :value="r"
              >
                {{ r }}×
              </option>
            </select></label
          >
          <div class="flex items-center justify-between">
            <button
              type="button"
              @click="previewVoice"
              :disabled="!zhSystem?.ready"
            >
              Preview voice
            </button>
            <a
              v-if="!multi"
              href="http://127.0.0.1:8882/"
              target="_blank"
              rel="noreferrer"
              >Open Voice Studio</a
            >
          </div>
        </div>
        <div v-show="!mandarin || section === 'Playback'">
          <template v-if="mandarin">
            <h3>Listening</h3>
            <label
              >Listening order<select v-model="listeningMode">
                <option
                  v-for="(label, mode) in modes"
                  :key="mode"
                  :value="mode"
                >
                  {{ label }}
                </option>
              </select></label
            >
            <label
              >Between languages (ms)<input
                type="number"
                required
                min="0"
                max="5000"
                :value="gap"
                @change="
                  gap = Math.min(
                    5000,
                    Math.max(
                      0,
                      Number(($event.target as HTMLInputElement).value),
                    ),
                  )
                "
            /></label>
            <label
              >Require both languages<input type="checkbox" v-model="strict"
            /></label>
          </template>
          <label
            >Headline only<input type="checkbox" v-model="prefs.headline"
          /></label>
          <label
            >{{ mandarin ? "English playback speed" : "Playback speed"
            }}<select v-model.number="speed" @change="playback">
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
          <label>
            Audio bar opacity {{ barOpacity }}%
            <input
              type="range"
              min="0"
              max="100"
              step="1"
              aria-label="Audio bar opacity"
              :aria-valuetext="barOpacity + '%'"
              v-model.number="barOpacity"
            />
          </label>
          <label
            >Between articles (ms)<input
              type="number"
              required
              min="0"
              max="10000"
              v-model.number="prefs.gap_ms"
          /></label>
        </div>
        <div v-show="!mandarin || section === 'Queue'">
          <label
            >Reverse display order<input
              type="checkbox"
              v-model="prefs.reverse"
          /></label>
          <label
            >Queue limit<input
              type="number"
              required
              min="1"
              max="500"
              v-model.number="prefs.queue_limit"
          /></label>
          <label
            >Follow playing article<select v-model="follow">
              <option value="smart">Smart follow</option>
              <option value="always">Always</option>
              <option value="off">Off</option>
            </select></label
          >
          <label
            >Prepare ahead (articles)<input
              type="number"
              required
              min="1"
              max="20"
              v-model.number="prefs.lookahead"
          /></label>
        </div>
        <div v-show="!mandarin || section === 'Storage'">
          <label
            >Storage limit (GB)<input
              type="number"
              required
              min="1"
              max="100"
              v-model.number="prefs.gb"
          /></label>
          <div v-if="storage && mandarin" class="meta">
            <h3>Storage</h3>
            English {{ (storage.en / 1e6).toFixed(1) }} MB · 中文
            {{ (storage.zh / 1e6).toFixed(1) }} MB · Previous
            {{ (storage.previous / 1e6).toFixed(1) }} MB
            <div>
              <button type="button" @click="clearCache('en')">
                Clear English</button
              ><button type="button" @click="clearCache('zh')">
                Clear Mandarin
              </button>
            </div>
          </div>
        </div>
        <p v-if="stats" class="meta">
          {{ stats.count }} files · {{ (stats.bytes / 1e6).toFixed(2) }} MB · No
          age expiry. Voice changes apply to missing audio only.
        </p>
        <div class="flex justify-between">
          <button
            v-if="!mandarin || section === 'Storage'"
            type="button"
            @click="clearCache()"
          >
            Clear cache</button
          ><button
            type="submit"
            class="primary ml-auto"
            :disabled="!voices.length && !mandarin"
          >
            Save preferences
          </button>
        </div>
      </form>
    </dialog>
    <dialog
      ref="choice"
      class="audio-options"
      @cancel="proposal = undefined"
      aria-label="Change listening queue"
    >
      <h2>A listening queue already exists</h2>
      <div class="flex flex-wrap gap-3">
        <button @click="replace(proposal || [])">Replace queue</button
        ><button @click="append">Append articles</button
        ><button @click="proposal = undefined">Cancel</button>
      </div>
    </dialog>
    <audio ref="player" aria-label="Article narration" preload="auto"></audio>
    <aside class="listen-drawer" v-if="q.drawer" aria-label="Listening queue">
      <div class="flex items-center justify-between">
        <h2>Listening queue</h2>
        <button aria-label="Close queue" @click="drawer"><X /></button>
      </div>
      <p class="meta">{{ q.rows.length }} articles · {{ q.summary }}</p>
      <p v-if="!q.rows.length">Choose Play All or add a headline.</p>
      <ol>
        <li
          v-for="(row, i) in q.rows"
          :key="row.id"
          :class="{ now: row.id === q.current }"
        >
          <button
            class="jump"
            :title="
              [n.details[row.id], n.zhDetails[row.id]]
                .filter(Boolean)
                .join(String.fromCharCode(10))
            "
            :aria-current="row.id === q.current ? 'true' : undefined"
            @click="jump(row.id)"
          >
            <small
              >{{ i + 1 }} ·
              {{
                row.id === active
                  ? phase
                  : row.id === preparing
                    ? "preparing"
                    : row.state +
                      (!mandarin && n.status[row.id] === "cached"
                        ? " · ready"
                        : "")
              }}<span v-if="mandarin">
                ·
                <template
                  v-for="lang in row.id === q.current ? order : tracks(q.mode)"
                  :key="lang"
                >
                  {{ trackLabel(row.id, lang) }}</template
                ></span
              ></small
            >{{
              row.title ||
              items.find((r) => r.id === row.id)?.title ||
              "Article " + row.id
            }}
          </button>
          <button
            v-if="row.id !== q.current"
            :aria-label="'Remove article ' + (i + 1)"
            @click="remove(row.id)"
          >
            <X />
          </button>
        </li>
      </ol>
      <div class="flex justify-between">
        <button @click="trim">Clear completed</button
        ><button
          title="Clear queue (Shift + X)"
          aria-keyshortcuts="Shift+X"
          @click="clear"
        >
          <Trash2 /> Clear queue
        </button>
      </div>
    </aside>
    <div v-if="q.clearFailed && !shown" class="queue-clear-error" role="status">
      Queue cleared here. The saved queue may return after reload.
      <button @click="q.persist()">Retry saving</button>
      <button aria-label="Dismiss queue save warning" @click="q.clearFailed = false"><X /></button>
    </div>
    <section
      v-if="shown"
      class="listen-bar"
      :style="{ '--bar-opacity': barOpacity + '%' }"
      aria-label="Listening player"
    >
      <div class="voice-info">
        <strong>{{
          q.recover
            ? "Resume listening?"
            : q.complete
              ? "Listening completed"
              : q.track?.title ||
                items.find((r) => r.id === q.current)?.title ||
                (q.current ? "Article " + q.current : "Listening queue")
        }}</strong>
        <span class="meta" v-if="q.current"
          ><template v-if="playbackReview">#{{ q.current }} · </template
          >{{ q.index + 1 }} / {{ q.rows.length }} · {{ phase }}</span
        >
        <button
          class="close-player"
          title="Close player and clear queue"
          aria-label="Close audio bar and clear queue"
          @click="clear"
        >
          <X />
        </button>
      </div>
      <div
        class="listen-message"
        role="status"
        v-if="n.notice || q.warning || collecting || q.complete"
      >
        {{ collecting ? "Collecting articles…" : n.notice }} {{ q.warning }}
        <template v-if="q.complete"
          >{{ q.summary }} · {{ clock(q.listened) }} listened</template
        >
        <button
          v-if="n.previous"
          @click="start(n.previous.id, 0, n.previous.clip)"
        >
          Play previous version
        </button>
        <button
          v-if="q.warning"
          aria-label="Dismiss queue warning"
          @click="q.warning = ''"
        >
          <X />
        </button>
      </div>
      <div class="transport">
        <template v-if="mandarin && q.current && !q.complete">
          <button
            v-if="order.length === 2"
            title="Previous language (Alt+K)"
            aria-label="Previous language"
            :disabled="q.language === order[0]"
            @click="languageStep(-1)"
          >
            ‹
          </button>
          <button
            class="language-tag"
            :data-lang="q.language"
            title="Restart language"
            @click="q.current && start(q.current, 0, undefined, true)"
          >
            {{ q.language === "zh" ? "中文" : "EN" }}
          </button>
          <button
            v-if="order.length === 2"
            title="Next language (Alt+J)"
            aria-label="Next language"
            :disabled="q.language === order[1]"
            @click="languageStep(1)"
          >
            ›
          </button>
        </template>
        <template v-if="q.complete"
          ><button @click="replay">Replay</button
          ><button
            v-if="q.rows.some((r) => r.state === 'failed')"
            @click="retry"
          >
            Retry failed</button
          ><button @click="clear">Close</button></template
        >
        <template v-else-if="q.recover"
          ><button @click="toggle">
            Resume listening · {{ clock(q.position) }}</button
          ><button @click="clear">Discard</button></template
        >
        <template v-else-if="q.current">
          <button
            :disabled="q.index <= 0"
            title="Previous queued article"
            aria-label="Previous queued article"
            @click="step(-1)"
          >
            <SkipBack />
          </button>
          <button
            class="listen-main"
            :aria-label="
              phase === 'blocked'
                ? 'Retry narration'
                : paused
                  ? 'Resume playback'
                  : 'Pause playback'
            "
            :title="paused ? 'Play' : 'Pause'"
            @click="toggle"
          >
            <Play v-if="paused" /><Pause v-else />
          </button>
          <button
            title="Next queued article"
            aria-label="Next queued article"
            @click="step(1)"
          >
            <SkipForward />
          </button>
          <span class="timeline"
            ><small>{{ clock(q.position) }}</small
            ><input
              aria-label="Seek narration"
              type="range"
              min="0"
              :max="duration"
              step=".1"
              :value="q.position"
              :disabled="!duration"
              @input="seek(+($event.target as HTMLInputElement).value)"
            /><small>{{ clock(duration) }}</small></span
          >
          <select
            aria-label="Player speed"
            v-model.number="rate"
            @change="playback"
          >
            <option
              v-for="v in [0.75, 0.85, 0.9, 0.95, 1, 1.1, 1.25, 1.5, 1.75, 2]"
              :key="v"
              :value="v"
            >
              {{ v }}×
            </option>
          </select>
          <input
            title="Volume"
            aria-label="Player volume"
            type="range"
            min="0"
            max="1"
            step=".01"
            v-model.number="volume"
            @input="playback"
          />
          <button
            title="Locate playing article"
            aria-label="Locate playing article"
            @click="locate()"
          >
            <LocateFixed />
          </button>
        </template>
        <button
          title="Listening queue"
          aria-label="Show listening queue"
          @click="drawer"
        >
          <ListMusic />
        </button>
        <button
          v-if="!q.complete && !q.recover"
          aria-label="Stop narration"
          title="Stop narration"
          @click="stop"
        >
          <Square />
        </button>
      </div>
    </section>
  </Teleport>
</template>
<style>
.audio-tabs {
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
  margin: 12px 0;
}
.audio-tabs button {
  font-size: 14px;
  border-radius: 7px;
  padding: 7px 8px;
}
.audio-tabs button[aria-pressed="true"] {
  background: #274465;
  color: #cae4ff;
}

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
.listen-bar,
.listen-drawer,
.play-options {
  background: #19232f;
  color: #e5eaf0;
  border: 1px solid #394b61;
  box-shadow: 0 10px 36px #0006;
  border-radius: 14px;
}
.listen-bar {
  background: rgb(25 35 47 / var(--bar-opacity, 25%));
  -webkit-backdrop-filter: blur(18px) saturate(135%);
  backdrop-filter: blur(18px) saturate(135%);
  border-color: rgb(181 211 244 / 26%);
  box-shadow:
    inset 0 1px rgb(255 255 255 / 8%),
    0 10px 36px #0006;
  text-shadow: 0 1px 3px #0009;
  position: fixed;
  z-index: 42;
  bottom: 10px;
  left: 50%;
  transform: translateX(-50%);
  width: min(94vw, 910px);
  padding: 10px 18px;
}
body:has(.listen-bar) {
  padding-bottom: var(--player-clearance, 190px);
}
body:has(.listen-bar) article {
  scroll-margin-bottom: var(--player-clearance, 190px);
}
.transport,
.voice-info,
.timeline,
.listen-message,
.listen-drawer li {
  display: flex;
  align-items: center;
  gap: 8px;
}
.listen-message {
  font-size: 13px;
  color: #a4cff9;
  flex-wrap: wrap;
}
.queue-clear-error {
  position: fixed;
  inset: auto 1rem 1rem;
  margin: auto;
  width: fit-content;
  max-width: calc(100% - 2rem);
  background: #1c2632;
  color: #fff;
  border: 1px solid #52657a;
  border-radius: 0.75rem;
  padding: 0.5rem 1rem;
  z-index: 50;
}
.voice-info .close-player {
  display: grid;
  place-items: center;
  min-width: 32px;
  min-height: 32px;
  padding: 4px;
  flex-shrink: 0;
}
.voice-info strong {
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  flex: 1;
}
.transport {
  flex-wrap: wrap;
}
.transport button,
.listen-drawer button,
.play-options button {
  min-height: 36px;
  justify-content: center;
  padding: 5px 9px;
}
.transport button:disabled {
  opacity: 0.38;
}
.listen-main {
  background: #215a90;
  border-radius: 50%;
}
.timeline {
  flex: 1;
  min-width: 140px;
  font-variant-numeric: tabular-nums;
}
.timeline input {
  min-width: 0;
  width: 100%;
}
.transport > input {
  width: 75px;
}
.transport select {
  background: #223447;
  color: #c2deff;
  border-radius: 6px;
  padding: 4px;
}
.listen-drawer {
  position: fixed;
  z-index: 43;
  right: 12px;
  top: 12px;
  width: min(92vw, 390px);
  padding: 18px;
  max-height: calc(100dvh - 200px);
  overflow: auto;
}
.listen-drawer li {
  border-bottom: 1px solid #344153;
}
.listen-drawer .jump {
  display: block;
  text-align: left;
  flex: 1;
}
.jump small {
  display: block;
  color: #95bce3;
}
.now {
  background: #213951;
}
article[data-playing] {
  box-shadow: inset 4px 0 #67b3ff;
  background-image: linear-gradient(#3189dd22, #3189dd22);
}
article[data-playing="paused"] {
  box-shadow: inset 4px 0 #6683a2;
}
.play-options {
  position: absolute;
  right: 0;
  top: 100%;
  z-index: 20;
  padding: 8px;
  min-width: 195px;
}
.play-menu {
  position: relative;
  display: flex;
  align-items: center;
  color: var(--blue);
}
.play-menu button {
  white-space: nowrap;
  gap: 5px;
  padding: 6px;
}
main > div:has(.play-menu) {
  flex-wrap: wrap;
}
@media (max-width: 620px) {
  .timeline {
    order: 5;
    flex-basis: 100%;
  }
  .transport {
    gap: 2px;
  }
  .transport button {
    padding: 5px;
  }
  .transport > input {
    width: 44px;
  }
  .listen-bar {
    padding: 8px;
  }
  .voice-info {
    font-size: 13px;
  }
  .listen-drawer {
    max-height: calc(100dvh - 205px);
  }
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
