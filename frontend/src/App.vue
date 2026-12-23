<script setup lang="ts">
import { ref, onMounted } from "vue";
import {
  Newspaper,
  Star,
  Inbox,
  Layers,
  RefreshCw,
  ArrowUpRight,
  LogOut,
  Menu,
  X,
  ChevronDown,
  Folder,
} from "@lucide/vue";
import { merge, stamp, type Entry, type Page, type Category } from "./feed";
const views = [
  { id: "unread", name: "Unread", icon: Inbox },
  { id: "all", name: "All articles", icon: Layers },
  { id: "starred", name: "Starred", icon: Star },
];
const signed = ref(false),
  password = ref(""),
  error = ref(""),
  busy = ref(false),
  menu = ref(false);
const categories = ref<Category[]>([]),
  category = ref<Category>(),
  view = ref(views[0]);
const entries = ref<Entry[]>([]),
  total = ref(0),
  offset = ref(0);
const dialog = ref<HTMLDialogElement>(),
  detail = ref<Entry & { contentText: string }>();
let generation = 0;
let retry: () => void;
function clear() {
  generation++;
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
async function api<T>(path: string, body?: object): Promise<T> {
  const res = await fetch(
    "/api/" + path,
    body
      ? {
          method: "POST",
          headers: { "Content-Type": "application/json", "X-Reader": "1" },
          body: JSON.stringify(body),
        }
      : {},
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
    await api(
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
onMounted(() => auth("session"));
async function load(append = false) {
  const current = ++generation;
  menu.value = false;
  busy.value = true;
  error.value = "";
  if (!append) {
    entries.value = [];
    offset.value = 0;
    total.value = 0;
  }
  const query = new URLSearchParams({
    view: view.value.id,
    offset: String(offset.value),
  });
  if (category.value) query.set("category", String(category.value.id));
  try {
    const [cats, page] = await Promise.all([
      append ? categories.value : api<Category[]>("categories"),
      api<Page>("entries?" + query),
    ]);
    if (current !== generation) return;
    categories.value = cats;
    entries.value = merge(entries.value, page.items);
    offset.value += page.items.length;
    total.value = page.total;
    if (!page.items.length && offset.value < total.value)
      throw Error("Page unavailable. Refresh the list.");
  } catch (e) {
    if (current === generation) {
      error.value = message(e);
      retry = () => load(append);
    }
  } finally {
    if (current === generation) busy.value = false;
  }
}
async function open(item: Entry) {
  const current = ++generation;
  busy.value = true;
  error.value = "";
  try {
    const result = await api<Entry & { contentText: string }>(
      "entries/" + item.id,
    );
    if (current === generation) {
      detail.value = result;
      dialog.value?.showModal();
    }
  } catch (e) {
    if (current === generation) {
      error.value = message(e);
      retry = () => open(item);
    }
  } finally {
    if (current === generation) busy.value = false;
  }
}
</script>
<template>
  <header class="flex items-center gap-3">
    <button
      v-if="signed"
      class="mobile"
      aria-label="Navigation"
      :aria-expanded="menu"
      @click="menu = !menu"
    >
      <Menu />
    </button>
    <Newspaper class="brand" /><strong>News Intelligence Reader</strong>
    <span class="badge ml-auto">Sample data · Read only</span>
    <button
      v-if="signed"
      aria-label="Sign out"
      title="Sign out"
      :disabled="busy"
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
    <button class="primary" :disabled="busy">Sign in</button>
  </form>
  <div v-else class="shell">
    <nav :class="{ expanded: menu }" aria-label="Library">
      <small>LIBRARY</small>
      <button
        v-for="v in views"
        :key="v.id"
        :aria-pressed="v.id === view.id"
        @click="
          view = v;
          load();
        "
      >
        <component :is="v.icon" />{{ v.name }}
      </button>
      <small>CATEGORIES</small>
      <button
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
        :aria-pressed="category?.id === c.id"
        @click="
          category = c;
          load();
        "
      >
        <span class="dot"></span>{{ c.title }}
      </button>
    </nav>
    <main>
      <div class="flex items-center gap-3">
        <h1>{{ category?.title || view.name }}</h1>
        <button
          class="ml-auto"
          aria-label="Refresh"
          title="Refresh"
          :disabled="busy"
          @click="load()"
        >
          <RefreshCw />
        </button>
      </div>
      <p class="meta" aria-live="polite">
        {{ category ? view.name + " · " : ""
        }}{{
          busy ? "Loading…" : entries.length + " of " + total + " articles"
        }}
      </p>
      <div v-if="error" role="alert">
        {{ error }} <button @click="retry()">Retry</button>
      </div>
      <p v-else-if="!busy && !entries.length" class="py-10">
        No articles in this view.
      </p>
      <article v-for="item in entries" :key="item.id">
        <div class="meta flex items-center gap-2 flex-wrap">
          <b>{{ item.sourceTitle }}</b> · {{ stamp(item.publishedAt) }}
          <Star v-if="item.starred" aria-label="Starred" class="star" />
          <span class="ml-auto">{{ item.status }}</span>
        </div>
        <h2>
          <button :aria-disabled="busy" @click="!busy && open(item)">
            {{ item.title }}
          </button>
        </h2>
        <p>{{ item.excerpt || "No feed text available." }}</p>
        <a
          v-if="item.originalUrl"
          :href="item.originalUrl"
          target="_blank"
          rel="noopener noreferrer"
          >Original <ArrowUpRight
        /></a>
      </article>
      <button
        v-if="offset < total && !error"
        :disabled="busy"
        class="primary mx-auto"
        @click="load(true)"
      >
        Load more <ChevronDown />
      </button>
    </main>
    <dialog ref="dialog" aria-labelledby="article-title">
      <button
        class="ml-auto"
        aria-label="Close article"
        autofocus
        @click="dialog?.close()"
      >
        <X />
      </button>
      <template v-if="detail"
        ><small>RSS FEED CONTENT</small>
        <h2 id="article-title">{{ detail.title }}</h2>
        <p class="meta">
          {{ detail.sourceTitle }} · {{ stamp(detail.publishedAt) }}
        </p>
        <p class="my-6">
          {{ detail.contentText || "No feed text available." }}
        </p>
        <a
          v-if="detail.originalUrl"
          :href="detail.originalUrl"
          target="_blank"
          rel="noopener noreferrer"
          >Original <ArrowUpRight /></a
      ></template>
    </dialog>
  </div>
</template>
