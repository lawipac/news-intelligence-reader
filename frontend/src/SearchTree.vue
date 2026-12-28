<script setup lang="ts">
import { ref } from "vue";
import { ChevronRight, Search, X } from "@lucide/vue";
import { prefs } from "./account";
const props = defineProps<{ active: string; blocked: boolean }>();
const emit = defineEmits<{ choose: [query: string] }>();
type Saved = { query: string; total: number };
const key = "reader.searches";
const rows = ref<Saved[]>(JSON.parse(prefs.getItem(key) ?? "[]"));
const expanded = ref(true),
  dialog = ref<HTMLDialogElement>(),
  text = ref(""),
  error = ref("");
const removed = ref<{ row: Saved; index: number }>();
function persist() {
  prefs.setItem(key, JSON.stringify(rows.value));
}
function find(query: string) {
  return rows.value.find((r) => r.query.toLowerCase() === query.toLowerCase());
}
function open() {
  text.value = "";
  error.value = "";
  dialog.value?.showModal();
}
function submit() {
  const query = text.value.trim().replace(/\s+/g, " ");
  if (!/[\p{L}\p{N}]/u.test(query)) {
    error.value = "Enter a keyword.";
    return;
  }
  const existing = find(query);
  if (!existing && rows.value.length >= 20) {
    error.value = "Remove a saved search before adding another (20 maximum).";
    return;
  }
  expanded.value = true;
  dialog.value?.close();
  emit("choose", existing?.query ?? query);
}
function remember(query: string, total: number) {
  const existing = find(query);
  if (existing) existing.total = total;
  else rows.value.unshift({ query, total });
  if (rows.value.length >= 20) removed.value = undefined;
  persist();
}
function remove(index: number) {
  const [row] = rows.value.splice(index, 1);
  removed.value = { row, index };
  persist();
  if (row.query === props.active) emit("choose", "");
}
function undo() {
  if (!removed.value) return;
  const { row, index } = removed.value;
  if (!find(row.query) && rows.value.length < 20)
    rows.value.splice(index, 0, row);
  removed.value = undefined;
  persist();
}
defineExpose({ remember, open });
</script>
<template>
  <div class="search-line">
    <button :aria-expanded="expanded" @click="expanded = !expanded">
      <ChevronRight :class="{ turned: expanded }" />Search
    </button>
    <button
      title="Search article history (/)"
      aria-keyshortcuts="/"
      aria-label="Search article history"
      :disabled="blocked"
      @click="open"
    >
      <Search />
    </button>
  </div>
  <template v-if="expanded">
    <div v-for="(row, i) in rows" :key="row.query" class="search-line">
      <button
        class="query"
        :aria-pressed="active === row.query"
        :disabled="blocked"
        :title="row.query"
        @click="emit('choose', row.query)"
      >
        <span class="ordinal">{{ i + 1 }}.</span>
        <span class="keyword">{{ row.query }}</span><sup
          v-if="row.total"
          title="Results at last search"
          >{{ row.total }}</sup
        >
      </button>
      <button
        class="remove"
        :disabled="blocked"
        :aria-label="'Remove search: ' + row.query"
        :title="'Remove search: ' + row.query"
        @click="remove(i)"
      >
        <sup>×</sup>
      </button>
    </div>
    <div v-if="removed" class="search-line undo" role="status">
      Search removed<button :disabled="blocked" @click="undo">Undo</button>
    </div>
  </template>
  <Teleport to="body">
    <dialog
      ref="dialog"
      aria-labelledby="search-title"
      @keydown.stop
      @keydown.esc.prevent="dialog?.close()"
    >
      <form @submit.prevent="submit">
        <div class="flex items-center justify-between">
          <h2 id="search-title">Search article history</h2>
          <button
            type="button"
            aria-label="Close search"
            @click="dialog?.close()"
          >
            <X />
          </button>
        </div>
        <p class="meta">
          Search original articles, including read and unread news. Searches are
          saved to your account.
        </p>
        <input
          autofocus
          type="search"
          aria-label="English keywords"
          maxlength="120"
          v-model="text"
          required
          placeholder="English keywords"
        />
        <p role="alert" v-if="error">{{ error }}</p>
        <button class="primary ml-auto" :disabled="blocked">
          <Search />Search
        </button>
      </form>
    </dialog>
  </Teleport>
</template>
<style scoped>
.search-line {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 44px;
  align-items: center;
}
.search-line button:last-child {
  justify-content: center !important;
  padding: 0;
}
.turned {
  transform: rotate(90deg);
}
.query {
  min-width: 0;
  padding-left: 12px;
  gap: 4px;
}
.ordinal {
  flex: 0 0 2ch;
  color: #acbed3;
  font-variant-numeric: tabular-nums;
  text-align: right;
}
.keyword {
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.remove sup {
  font-size: 18px;
  color: #acbed3;
}
.remove:hover sup {
  color: #ffae96;
}
.undo {
  font-size: 13px;
  color: #aeb8c5;
  padding-left: 12px;
}
dialog {
  width: min(430px, 94vw);
}
input {
  width: 100%;
  margin: 16px 0;
  padding: 10px;
  background: #233246;
  border-radius: 6px;
  color: inherit;
}
</style>
