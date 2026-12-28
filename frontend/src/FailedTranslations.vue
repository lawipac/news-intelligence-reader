<script setup lang="ts">
import { onUnmounted, ref, watch } from "vue";
import { RefreshCw } from "@lucide/vue";
import type { Entry } from "./feed";
type Failure = {
  id: number;
  source: string;
  failed: number;
  reason: string;
  item?: Entry;
  error?: string;
};
const props = defineProps<{
  open: boolean;
  meaningless?: boolean;
  prior?: number;
  api: <T>(
    path: string,
    body?: object,
    method?: string,
    signal?: AbortSignal,
  ) => Promise<T>;
}>();
const emit = defineEmits<{ count: [number]; resolved: [number] }>();
const rows = ref<Failure[]>([]),
  total = ref(0),
  offset = ref(0),
  retrying = ref<number>(),
  loading = ref(false),
  error = ref("");
let revision = 0;
async function refresh(force = false) {
  if (retrying.value !== undefined || (!force && loading.value)) return;
  const token = ++revision;
  loading.value = true;
  try {
    const data = await props.api<{ items: Failure[]; total: number }>(
      (props.meaningless
        ? "translation/meaningless?offset="
        : "translation/failures?offset=") + offset.value,
    );
    if (token !== revision) return;
    error.value = "";
    total.value = data.total;
    emit("count", data.total);
    if (!props.open) return;
    if (!data.items.length && offset.value > 0) {
      offset.value = Math.max(0, Math.floor((data.total - 1) / 10) * 10);
      return void refresh(true);
    }
    const previous = rows.value;
    for (const row of data.items) {
      const old = previous.find(
        (r) => r.id === row.id && r.source === row.source,
      );
      if (old?.item && !force) row.item = old.item;
    }
    rows.value = data.items;
    // Read through the signed-in Reader. Keep article text out of the failure index.
    for (const row of rows.value) {
      if (token !== revision) return;
      if (row.item) continue;
      try {
        row.item = await props.api<Entry>("entries/" + row.id);
      } catch (e) {
        row.error = (e as Error).message;
      }
    }
  } catch (e) {
    if (token === revision) error.value = (e as Error).message;
  } finally {
    if (token === revision) loading.value = false;
  }
}
async function inspect() {
  if (loading.value || retrying.value) return;
  const token = ++revision;
  loading.value = true;
  try {
    const data = await props.api<{ items: Failure[] }>(
      "translation/failures?offset=0",
    );
    for (const row of data.items) {
      if (token !== revision) return;
      await props.api<Entry>("entries/" + row.id);
    }
    emit("resolved", 0);
    if (token === revision) void refresh(true);
  } catch (e) {
    if (token === revision) {
      error.value = (e as Error).message;
      loading.value = false;
    }
  }
}
async function remove(row: Failure) {
  if (
    retrying.value !== undefined ||
    !window.confirm(
      "Delete this article from your Reader? It will stay in Miniflux. A changed article can appear again.",
    )
  )
    return;
  retrying.value = row.id;
  try {
    await props.api(
      "translation/meaningless/" + row.id + "?source=" + row.source,
      {},
      "DELETE",
    );
    emit("resolved", row.id);
  } catch (e) {
    row.error = (e as Error).message;
  } finally {
    retrying.value = undefined;
    void refresh();
  }
}
async function retry(row: Failure) {
  if (retrying.value !== undefined) return;
  retrying.value = row.id;
  row.error = "";
  try {
    await props.api(
      "translation/" + row.id,
      { source: row.source },
      "POST",
      AbortSignal.timeout(64000),
    );
    emit("resolved", row.id);
  } catch (e) {
    row.error = (e as Error).message;
  } finally {
    retrying.value = undefined;
    void refresh();
  }
}
function page(delta: number) {
  offset.value += delta;
  void refresh(true);
}
watch(
  () => props.open,
  () => {
    offset.value = 0;
    rows.value = [];
    void refresh(true);
  },
  { immediate: true },
);
const timer = window.setInterval(() => {
  if (!document.hidden) void refresh();
}, 20000);
onUnmounted(() => {
  revision++;
  clearInterval(timer);
});
defineExpose({ refresh });
</script>
<template>
  <main v-show="open">
    <div class="flex items-center gap-3">
      <h1>{{ meaningless ? "Meaningless" : "Failed translations" }}</h1>
      <button
        class="ml-auto"
        :aria-label="
          meaningless
            ? 'Refresh meaningless articles'
            : 'Refresh failed translations'
        "
        :disabled="loading || !!retrying"
        @click="refresh(true)"
      >
        <RefreshCw />
      </button>
    </div>
    <p class="meta" role="status">
      <template v-if="meaningless"
        >{{ total }} skipped · Translation and audio are disabled for these
        entries. Deleting affects only your Reader.</template
      >
      <template v-else
        >{{ total }} unresolved across all feeds · Successful retries leave this
        list.</template
      >
    </p>
    <button
      v-if="meaningless && prior"
      :disabled="loading || !!retrying"
      @click="inspect"
    >
      Check latest {{ Math.min(10, prior) }} failed translations
    </button>
    <p v-if="error" role="alert">{{ error }}</p>
    <p v-else-if="!rows.length">
      {{
        loading
          ? "Checking…"
          : meaningless
            ? "No meaningless articles."
            : "No failed translations."
      }}
    </p>
    <article v-for="row in rows" :key="row.id">
      <small
        >{{ row.item?.sourceTitle || "Article #" + row.id }} ·
        {{ new Date(row.failed).toLocaleString() }}</small
      >
      <h2 v-if="row.item">{{ row.item.title }}</h2>
      <p v-if="row.item">{{ row.item.excerpt }}</p>
      <p class="reason">{{ row.error || row.reason }}</p>
      <button
        v-if="meaningless && row.item"
        :disabled="!!retrying || loading"
        @click="remove(row)"
      >
        Delete from Reader
      </button>
      <button
        v-else-if="row.item"
        :disabled="!!retrying || loading"
        @click="retry(row)"
      >
        {{ retrying === row.id ? "Translating…" : "Retry translation" }}
      </button>
    </article>
    <div v-if="total > 10" class="flex items-center gap-3">
      <button :disabled="!offset || loading || !!retrying" @click="page(-10)">
        Previous
      </button>
      {{ offset + 1 }}–{{ offset + rows.length }} of {{ total }}
      <button
        :disabled="offset + rows.length >= total || loading || !!retrying"
        @click="page(10)"
      >
        Next
      </button>
    </div>
  </main>
</template>
<style scoped>
.reason {
  color: #ffbc91;
  margin: 0.6rem 0;
}
article {
  overflow-wrap: anywhere;
}
h2 {
  margin: 0.5rem 0;
  font-size: 1.2rem;
}
</style>
