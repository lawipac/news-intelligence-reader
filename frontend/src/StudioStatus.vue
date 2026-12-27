<script setup lang="ts">
import { deployed, multi } from "./account";
import { onMounted, ref } from "vue";
import VoiceReview from "./VoiceReview.vue";
import type { Inputs } from "./useNarration";
type Probe = {
  name: string;
  state: string;
  device: string;
  revision?: string;
  model?: string;
  phonemes?: string;
};

const props = defineProps<{
  api: Inputs["api"];
  sample: boolean;
  summary: {
    armed: boolean;
    storage: Record<string, number>;
    batches: { state: string; failed: number; created: number }[];
    metrics: Record<string, { median: number; p95: number }>;
  };
}>();
const results = ref<Probe[]>([]);
const busy = ref(false),
  message = ref("");
async function refresh() {
  busy.value = true;
  results.value = [];
  try {
    results.value = await props.api<Probe[]>("preparation/status");
    message.value = "Checked " + new Date().toLocaleTimeString();
  } catch {
    message.value =
      "Status unavailable. Check your Reader session and backend version.";
  } finally {
    busy.value = false;
  }
}
function save() {
  const { storage, metrics, armed, batches } = props.summary;
  const json = JSON.stringify(
    {
      build: document.querySelector(".reader-version")?.textContent,
      providers: results.value,
      storage,
      metrics,
      armed,
      batches: batches.map(({ state, failed, created }) => ({
        state,
        failed,
        created,
      })),
    },
    null,
    2,
  );
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([json], { type: "application/json" }));
  a.download = "reader-status.json";
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}
onMounted(refresh);
</script>
<template>
  <section aria-label="Local services">
    <VoiceReview v-if="sample" />
    <p>
      {{
        sample
          ? "Synthetic library · Miniflux disconnected"
          : "Verified Miniflux session"
      }}
      · Scheduler {{ summary.armed ? "armed" : "inactive" }}
    </p>
    <p role="status">{{ busy ? "Checking services…" : message }}</p>
    <div v-for="r in results" :key="r.name" class="studio">
      <strong>{{ r.name }}</strong> · {{ r.state }}
      <span v-if="r.model"> · {{ r.model }}</span>
      <span v-if="r.device !== 'Unknown'">· {{ r.device }}</span>
      <small v-if="r.revision"> · {{ r.revision }}</small>
      <small v-if="r.phonemes">
        · English phonemes {{ r.phonemes.toLowerCase() }}</small
      >
    </div>
    <p
      v-if="
        results.some((r) =>
          [
            'Unavailable',
            'Timed out',
            'Check compatibility',
            'Check credentials',
          ].includes(r.state),
        )
      "
    >
      Check the indicated Studio, its Reader key and API version, then refresh.
      Existing cached tracks can still play.
    </p>
    <p>
      {{ summary.storage.enCount }} English ·
      {{ summary.storage.textCount }} translations ·
      {{ summary.storage.zhCount }} Mandarin <br />{{
        summary.storage.free == null
          ? "Disk space unknown"
          : (summary.storage.free / 1e9).toFixed(1) + " GB free"
      }}
    </p>
    <p>
      Recent batches ·
      {{ summary.batches.reduce((n, b) => n + b.failed, 0) }} failed items<br />
      Last successful batch started
      {{
        summary.batches.find((b) => b.state === "done" && !b.failed)?.created
          ? new Date(
              summary.batches.find((b) => b.state === "done" && !b.failed)!
                .created * 1000,
            ).toLocaleString()
          : "—"
      }}
    </p>
    <div class="actions">
      <button :disabled="busy" @click="refresh">Refresh status</button
      ><button :disabled="!results.length" @click="save">
        Export diagnostics
      </button>
    </div>
    <p v-if="!multi">
      Pronunciation dictionaries ·
      <a href="http://127.0.0.1:8880/" target="_blank" rel="noopener noreferrer"
        >English Studio</a
      >
      ·
      <a href="http://127.0.0.1:8882/" target="_blank" rel="noopener noreferrer"
        >Mandarin Studio</a
      >
    </p>
    <small v-if="multi && !deployed"
      >These service responses and audio clips are simulated.</small
    >
    <small v-else
      >Health checks query local metadata only. Unverified means the Studio does
      not report the capability.</small
    >
  </section>
</template>
<style scoped>
.studio {
  padding: 0.6rem 0;
  border-bottom: 1px solid #526175;
}
a {
  color: inherit;
}
.actions {
  display: flex;
  gap: 0.5rem;
  flex-wrap: wrap;
}
</style>
