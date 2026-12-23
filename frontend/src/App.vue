<script setup lang="ts">
import { localTime } from "./feed";
import ArticleActions from "./ArticleActions.vue";
import { useEntryActions } from "./useEntryActions";
import { ref, onMounted, onUnmounted, computed, watchEffect } from "vue";
import {
  Newspaper,
  Star,
  Inbox,
  Layers,
  RefreshCw,
  LogOut,
  Menu,
  Keyboard,
  X,
  ChevronDown,
  Folder,
} from "@lucide/vue";
import {
  merge,
  matches,
  title,
  type Counts,
  type Entry,
  type Page,
  type Category,
} from "./feed";
const views = [
  { id: "unread", name: "Unread", icon: Inbox },
  { id: "all", name: "All articles", icon: Layers },
  { id: "starred", name: "Starred", icon: Star },
];
const preview = ref(false),
  diagnostics = ref<HTMLDialogElement>();
const lastRefresh = ref(""),
  latency = ref<number>(),
  connection = ref("Waiting"),
  freshness = ref("");
const sourceName = computed(() => (preview.value ? "Mock API" : "Sample data"));
const badge = computed(() =>
  connection.value === "Unavailable" ||
  connection.value === "Authentication failed"
    ? connection.value
    : sourceName.value + (editable.value ? "" : " · Read only"),
);
let scope = "";
function failed(reason: string) {
  connection.value = reason.includes("authentication failed")
    ? "Authentication failed"
    : "Unavailable";
}
function refresh() {
  diagnostics.value?.close();
  void load(false, true);
}
const signed = ref(false),
  password = ref(""),
  error = ref(""),
  busy = ref(false),
  menu = ref(false);
const categories = ref<Category[]>([]),
  category = ref<Category>(),
  view = ref(views[0]);
const entries = ref<Entry[]>([]),
  total = ref(0);
const dialog = ref<HTMLDialogElement>(),
  detail = ref<Entry>();
const counts = ref<Counts>(),
  editable = ref(false),
  shortcuts = ref(true);
const { perform, pending, notice, uncertain, slow, resume, reset } =
  useEntryActions(api, counts, signed, editable, busy);
const blocked = computed(() => busy.value || !!pending.value);
const offset = computed(
  () => entries.value.filter((item) => matches(item, view.value.id)).length,
);
const selected = ref<number>();
const hasMore = ref(false);
watchEffect(() => {
  document.title = signed.value
    ? title(counts.value, view.value.id, category.value)
    : "News Intelligence Reader";
});
let generation = 0;
let retry: () => void;
function clear() {
  generation++;
  reset();
  preview.value = false;
  lastRefresh.value = "";
  latency.value = undefined;
  scope = "";
  connection.value = "Waiting";
  freshness.value = "";
  diagnostics.value?.close();
  counts.value = undefined;
  editable.value = false;
  selected.value = undefined;
  signed.value = false;
  entries.value = [];
  categories.value = [];
  category.value = undefined;
  detail.value = undefined;
  dialog.value?.close();
  busy.value = false;
  menu.value = false;
  error.value = "";
}
async function api<T>(
  path: string,
  body?: object,
  method = "POST",
  signal?: AbortSignal,
): Promise<T> {
  const res = await fetch(
    "/api/" + path,
    body
      ? {
          method,
          signal: signal ?? AbortSignal.timeout(20000),
          headers: { "Content-Type": "application/json", "X-Reader": "1" },
          body: JSON.stringify(body),
        }
      : { signal: signal ?? AbortSignal.timeout(20000) },
  );
  if (!res.ok) {
    if (res.status === 401 && signed.value) clear();
    throw Error(
      (await res.json().catch(() => null))?.detail || "Reader unavailable",
    );
  }
  return res.json();
}
function message(e: unknown) {
  return e instanceof TypeError
    ? "Connection failed. Check the local reader."
    : String((e as Error).message);
}
async function auth(action: string) {
  busy.value = true;
  error.value = "";
  try {
    const session = await api<{ editable: boolean; source: string }>(
      "auth/" + action,
      action === "session"
        ? undefined
        : action === "login"
          ? { password: password.value }
          : {},
    );
    if (action === "logout") {
      clear();
      return;
    }
    preview.value = session.source === "preview";
    editable.value = !preview.value && session.editable;
    signed.value = true;
    await load();
  } catch (e) {
    error.value =
      action === "session" && message(e) === "Sign in required"
        ? ""
        : message(e);
    busy.value = false;
  } finally {
    password.value = "";
  }
}

async function load(append = false, force = false) {
  if (pending.value) return;
  const current = ++generation;
  const nextScope = view.value.id + "-" + (category.value?.id ?? 0);
  const same = scope === nextScope;
  const start = performance.now();
  menu.value = false;
  busy.value = true;
  error.value = "";
  notice.value = "";
  if (!same) {
    entries.value = [];
    total.value = 0;
    hasMore.value = false;
    selected.value = undefined;
    counts.value = undefined;
    freshness.value = "";
    lastRefresh.value = "";
  }
  if (connection.value === "Unavailable") connection.value = "Reconnecting";
  const query = new URLSearchParams({
    view: view.value.id,
    offset: String(append ? offset.value : 0),
  });
  const counterQuery = new URLSearchParams({ refresh: String(force) });
  if (category.value) {
    query.set("category", String(category.value.id));
    counterQuery.set("category", String(category.value.id));
  }
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), 20000);
  const watchdog = setTimeout(() => {
    if (current !== generation) return;
    generation++;
    busy.value = false;
    failed("Timeout");
    error.value = "Request timed out. Retry to refresh.";
    freshness.value = same ? "Showing earlier results." : "";
    retry = () => load(append, true);
  }, 25000);
  try {
    const read = <T,>(path: string) =>
      api<T>(path, undefined, "GET", controller.signal);
    const categoryRead = append
      ? categories.value
      : read<Category[]>("categories?refresh=" + force);
    const [cats, page, latest] = await Promise.all([
      categoryRead,
      read<Page>("entries?" + query),
      Promise.resolve(categoryRead)
        .then(() => read<Counts>("counts?" + counterQuery))
        .catch((e) => {
          if (
            message(e).includes("authentication failed") ||
            controller.signal.aborted
          )
            throw e;
          return undefined;
        }),
    ]);
    if (current !== generation) return;
    const next = merge(append ? entries.value : [], page.items);
    if (
      (!page.items.length && page.offset < page.total) ||
      (append &&
        next.length === entries.value.length &&
        page.offset < page.total)
    )
      throw Error("Page unavailable. Refresh the list.");
    scope = nextScope;
    categories.value = cats;
    counts.value = latest;
    entries.value = next;
    if (!append) selected.value = undefined;
    total.value = page.total + entries.value.length - offset.value;
    hasMore.value = offset.value < page.total;
    if (!page.historyAvailable) notice.value = "Activity history unavailable.";
    connection.value = "Connected";
    if (!append) lastRefresh.value = new Date().toISOString();
    freshness.value = "";
    latency.value = Math.round(performance.now() - start);
    if (!latest || Object.values(latest.categories).some((n) => n === null)) {
      notice.value = "Some unread counts are unavailable.";
      connection.value = "Partial results";
    }
  } catch (e) {
    if (current === generation) {
      error.value = controller.signal.aborted
        ? "Reader request timed out."
        : message(e);
      failed(error.value);
      if (same && lastRefresh.value)
        freshness.value =
          "Showing articles from " + localTime(lastRefresh.value) + ".";
      retry = () => load(append, !append);
    }
  } finally {
    clearTimeout(timer);
    clearTimeout(watchdog);
    controller.abort();
    if (current === generation) busy.value = false;
  }
}
async function open(item: Entry) {
  if (blocked.value) return;
  const current = ++generation;
  busy.value = true;
  error.value = "";
  try {
    const result = await api<Entry>("entries/" + item.id);
    if (current === generation) {
      Object.assign(item, result);
      detail.value = item;
      if (!result.historyAvailable)
        notice.value = "Activity history unavailable.";
      dialog.value?.showModal();
    }
  } catch (e) {
    if (current === generation) {
      error.value = message(e);
      failed(error.value);
      retry = () => open(item);
    }
  } finally {
    if (current === generation) busy.value = false;
  }
}
const help = ref<HTMLDialogElement>();
const keys = [
  ["J", "Next article"],
  ["K", "Previous article"],
  ["Enter", "Open the focused headline"],
  ["M", "Mark as read or unread"],
  ["S", "Star or unstar"],
  ["O", "Open original in a new tab"],
  ["Esc", "Close article or shortcut help"],
];
function key(event: KeyboardEvent) {
  if (help.value?.open) return;
  if (
    !signed.value ||
    !shortcuts.value ||
    event.altKey ||
    event.ctrlKey ||
    event.metaKey ||
    event.shiftKey ||
    event.isComposing ||
    event.repeat
  )
    return;
  const target = event.target as HTMLElement;
  if (target.closest("input,textarea,select,[contenteditable]")) return;
  const k = event.key.toLowerCase();
  if (blocked.value || menu.value || diagnostics.value?.open) return;
  const modal = dialog.value?.open;
  const index = entries.value.findIndex((e) => e.id === selected.value);
  if (!modal && (k === "j" || k === "k")) {
    event.preventDefault();
    const next = Math.max(
      0,
      Math.min(entries.value.length - 1, index + (k === "j" ? 1 : -1)),
    );
    document
      .querySelectorAll<HTMLButtonElement>("article h2 button")
      [next]?.focus();
    return;
  }
  const item = modal ? detail.value : entries.value[index];
  if (!item || (!modal && target.closest("nav,header"))) return;
  if (k === "enter" && !modal && !target.closest("button,a")) void open(item);
  if (k === "s" || k === "m") {
    event.preventDefault();
    void perform(item, k === "s" ? "star" : "status");
  }
  if (k === "o" && item.originalUrl)
    window.open(item.originalUrl, "_blank", "noopener,noreferrer");
}
async function recover() {
  resume();
  if (document.hidden || blocked.value) return;
  if (
    preview.value &&
    lastRefresh.value &&
    Date.now() - Date.parse(lastRefresh.value) > 300000
  )
    freshness.value =
      "Last refreshed " +
      localTime(lastRefresh.value) +
      ". Refresh for current results.";
  for (const entry of entries.value) {
    if (uncertain.has(entry.id)) await perform(entry, "state");
  }
}
onMounted(() => {
  void auth("session");
  document.addEventListener("keydown", key);
  document.addEventListener("visibilitychange", recover);
  window.addEventListener("online", recover);
});
onUnmounted(() => {
  reset();
  document.removeEventListener("keydown", key);
  document.removeEventListener("visibilitychange", recover);
  window.removeEventListener("online", recover);
});
</script>
<template>
  <header class="flex items-center gap-3">
    <button
      v-if="signed"
      class="mobile"
      :disabled="blocked"
      aria-label="Navigation"
      :aria-expanded="menu"
      @click="menu = !menu"
    >
      <Menu />
    </button>
    <Newspaper class="brand" /><strong>News Intelligence Reader</strong>
    <button
      v-if="signed"
      class="badge ml-auto"
      aria-label="Connection information"
      aria-haspopup="dialog"
      :disabled="blocked"
      :class="{
        offline:
          connection === 'Unavailable' ||
          connection === 'Authentication failed',
      }"
      @click="diagnostics?.showModal()"
    >
      {{
        connection === "Reconnecting" ? "Reconnecting…" : badge
      }}</button><span v-else class="ml-auto"></span>
    <button
      v-if="signed"
      aria-label="Sign out"
      title="Sign out"
      :disabled="blocked"
      @click="
        retry = () => auth('logout');
        auth('logout');
      "
    >
      <LogOut />
    </button>
  </header>
  <form v-if="!signed" class="login grid gap-4" @submit.prevent="auth('login')">
    <small>PRIVATE READER</small>
    <h1>Sign in</h1>
    <label for="password">Owner password</label>
    <input
      id="password"
      v-model="password"
      type="password"
      required
      autocomplete="current-password"
    />
    <p v-if="error" role="alert">{{ error }}</p>
    <button class="primary" :disabled="blocked">Sign in</button>
  </form>
  <div v-else class="shell">
    <nav :class="{ expanded: menu }" aria-label="Library">
      <small>LIBRARY</small>
      <button
        v-for="v in views"
        :key="v.id"
        :disabled="blocked"
        :aria-pressed="v.id === view.id"
        @click="
          view = v;
          load();
        "
      >
        <component :is="v.icon" />{{ v.name
        }}<sup
          v-if="
            v.id === 'unread'
              ? counts?.unread
              : v.id === 'starred'
                ? counts?.starredUnread
                : 0
          "
          >{{ v.id === "unread" ? counts?.unread : counts?.starredUnread
          }}<span class="sr-only"> unread</span></sup
        >
      </button>
      <small>CATEGORIES</small>
      <button
        :disabled="blocked"
        :aria-pressed="!category"
        @click="
          category = undefined;
          load();
        "
      >
        <Folder />All categories
      </button>
      <button
        v-for="c in categories"
        :key="c.id"
        :disabled="blocked"
        :aria-pressed="category?.id === c.id"
        @click="
          category = c;
          load();
        "
      >
        <span class="dot"></span>{{ c.title
        }}<sup v-if="counts?.categories[c.id]"
          >{{ counts.categories[c.id]
          }}<span class="sr-only"> unread</span></sup
        >
      </button>
      <div class="shortcut-row">
        <label class="shortcut"
          ><input type="checkbox" v-model="shortcuts" :disabled="blocked" />
          Keyboard shortcuts</label
        >
        <button
          aria-label="Show keyboard shortcuts"
          title="Show keyboard shortcuts"
          aria-haspopup="dialog"
          :disabled="blocked"
          @click="help?.showModal()"
        >
          <Keyboard />
        </button>
      </div>
    </nav>
    <dialog ref="help" class="shortcut-help" aria-labelledby="help-heading">
      <div class="flex items-center justify-between">
        <h2 id="help-heading">Keyboard shortcuts</h2>
        <button
          aria-label="Close shortcut help"
          autofocus
          @click="help?.close()"
        >
          <X />
        </button>
      </div>
      <p class="meta">Use J or K to select an article in the list.</p>
      <p v-if="!shortcuts" class="meta">Reader shortcuts are turned off.</p>
      <p v-if="!editable" class="meta">
        M and S are unavailable in read-only mode.
      </p>
      <dl>
        <div v-for="[keyName, action] in keys" :key="keyName">
          <dt>
            <kbd>{{ keyName }}</kbd>
          </dt>
          <dd>{{ action }}</dd>
        </div>
      </dl>
    </dialog>
    <dialog
      class="shortcut-help"
      ref="diagnostics"
      aria-labelledby="connection-heading"
    >
      <div class="flex items-center justify-between">
        <h2 id="connection-heading">Connection information</h2>
        <button
          aria-label="Close connection information"
          autofocus
          @click="diagnostics?.close()"
        >
          <X />
        </button>
      </div>
      <p class="meta">Synthetic articles only. No live Miniflux connection.</p>
      <dl class="connection-list">
        <div>
          <dt>Source</dt>
          <dd>{{ preview ? "Miniflux API mock" : "Sample reader" }}</dd>
        </div>
        <div>
          <dt>Mode</dt>
          <dd>{{ editable ? "Sample edits" : "Read only" }}</dd>
        </div>
        <div>
          <dt>Version</dt>
          <dd>Live version unverified</dd>
        </div>
        <div>
          <dt>Connection</dt>
          <dd>{{ connection }}</dd>
        </div>
        <div>
          <dt>Last refresh</dt>
          <dd>{{ localTime(lastRefresh) }}</dd>
        </div>
        <div>
          <dt>Last load</dt>
          <dd>{{ latency === undefined ? "Unavailable" : latency + " ms" }}</dd>
        </div>
      </dl>
      <button class="primary mt-4" :disabled="blocked" @click="refresh">
        <RefreshCw />Refresh
      </button>
    </dialog>
    <main>
      <div class="flex items-center gap-3">
        <h1>{{ category?.title || view.name }}</h1>
        <button
          class="ml-auto"
          aria-label="Refresh"
          title="Refresh"
          :disabled="blocked"
          @click="refresh"
        >
          <RefreshCw />
        </button>
      </div>
      <p class="meta" aria-live="polite">
        {{ category ? view.name + " · " : ""
        }}{{
          busy
            ? "Loading…"
            : entries.length +
              " of " +
              total +
              " articles" +
              (entries.length > offset ? " · includes retained articles" : "")
        }}
      </p>
      <p class="feedback" role="status" v-if="slow || notice">
        {{ slow ? "Synchronizing…" : notice }}
      </p>
      <p v-if="freshness" role="status" class="meta">{{ freshness }}</p>
      <div v-if="error" role="alert">
        {{ error }} <button :disabled="blocked" @click="retry()">Retry</button>
      </div>
      <p v-else-if="!busy && !entries.length" class="py-10">
        No articles in this view.
      </p>
      <article
        v-for="item in entries"
        :key="item.id"
        :class="item.status"
        @focusin="selected = item.id"
        @click="selected = item.id"
      >
        <ArticleActions
          :item="item"
          :editable="editable"
          :blocked="blocked"
          :pending="pending"
          :uncertain="uncertain.has(item.id)"
          @act="perform(item, $event)"
        />
        <h2>
          <button :aria-disabled="blocked" @click="open(item)">
            {{ item.title }}
          </button>
        </h2>
        <p>{{ item.excerpt || "No feed text available." }}</p>
      </article>
      <button
        v-if="hasMore && !error"
        :disabled="blocked || entries.some((e) => uncertain.has(e.id))"
        class="primary mx-auto"
        @click="load(true)"
      >
        Load more <ChevronDown />
      </button>
    </main>
    <dialog
      ref="dialog"
      aria-labelledby="article-title"
      @cancel="pending && $event.preventDefault()"
      @close="detail = undefined"
    >
      <button
        class="ml-auto"
        aria-label="Close article"
        autofocus
        :disabled="!!pending"
        @click="dialog?.close()"
      >
        <X />
      </button>
      <template v-if="detail">
        <small>RSS FEED CONTENT</small>
        <ArticleActions
          :item="detail"
          :editable="editable"
          :blocked="blocked"
          :pending="pending"
          :uncertain="uncertain.has(detail.id)"
          @act="perform(detail, $event)"
        />
        <p role="status" v-if="slow || notice">
          {{ slow ? "Synchronizing…" : notice }}
        </p>
        <h2 id="article-title">{{ detail.title }}</h2>
        <dl
          class="article-dates meta"
          aria-label="Article dates in Sydney time"
          aria-live="polite"
        >
          <div>
            <dt>Published</dt>
            <dd>{{ localTime(detail.publishedAt) }}</dd>
          </div>
          <div>
            <dt>Last read</dt>
            <dd>
              {{
                detail.activity.read
                  ? localTime(detail.activity.read)
                  : preview ||
                      detail.status === "read" ||
                      detail.historyAvailable === false
                    ? "Unavailable"
                    : "No recorded read"
              }}
            </dd>
          </div>
          <div v-if="detail.starred">
            <dt>Starred</dt>
            <dd>{{ localTime(detail.activity.star) }}</dd>
          </div>
        </dl>
        <p class="my-6">
          {{ detail.contentText || "No feed text available." }}
        </p>
      </template>
    </dialog>
  </div>
</template>
