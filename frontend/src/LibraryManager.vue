<script setup lang="ts">
import { ref, computed, onMounted, watch } from "vue";
import {
  ChevronRight,
  Plus,
  Settings2,
  X,
  Folder,
  RefreshCw,
  Pencil,
  Trash2,
} from "@lucide/vue";
import { staged, accountApi, prefs } from "./account";
import People from "./AccountManager.vue";
import "./management.css";
type Group = { id: number; title: string; hidden: boolean };
export type Subscription = Group & {
  category: number;
  url: string | null;
  disabled: boolean;
  unread: number;
  errors: number;
  error: string;
  checked: string;
};
type Catalog = { categories: Group[]; feeds: Subscription[] };
type Preview = {
  new: number;
  invalid: number;
  duplicates: number;
  categories: number;
  resuming: boolean;
  confirm: string;
  preview: { title: string; category: string; url: string }[];
};
type Choice = { title: string; url: string; type: string };
const props = defineProps<{
  blocked: boolean;
  counts?: Record<number, number | null>;
  inactive?: boolean;
  currentGroup?: number;
  feed?: number;
}>();
const emit = defineEmits<{ choose: [c?: Group, f?: Subscription] }>();
const lib = ref<Catalog>({ categories: [], feeds: [] }),
  expanded = ref(
    (prefs.getItem("expanded") || "").split(",").map(Number).filter(Boolean),
  );
function toggle(id: number) {
  expanded.value = expanded.value.includes(id)
    ? expanded.value.filter((n) => n !== id)
    : [...expanded.value, id];
  prefs.setItem("expanded", expanded.value.join(","));
}
const dialog = ref<HTMLDialogElement>(),
  tab = ref("Feeds"),
  busy = ref(false),
  problem = ref(""),
  note = ref("");
const query = ref(""),
  filter = ref("All"),
  selected = ref<number[]>([]),
  dest = ref(0);
const title = ref(""),
  url = ref(""),
  hidden = ref(false),
  disabled = ref(false),
  editing = ref(0),
  category = ref(0),
  choices = ref<Choice[]>([]);
const xml = ref(""),
  preview = ref<Preview>();
const feeds = computed(() =>
  lib.value.feeds.filter(
    (f) =>
      (f.title + " " + (f.url || ""))
        .toLowerCase()
        .includes(query.value.toLowerCase()) &&
      (filter.value === "All" ||
        (filter.value === "Disabled"
          ? f.disabled
          : filter.value === "Hidden"
            ? f.hidden
            : f.errors)),
  ),
);
function group(id: number) {
  return lib.value.categories.find((c) => c.id === id);
}
let version = 0;
async function sync(force = false) {
  const n = ++version;
  const result = await accountApi<Catalog>("manage/library?refresh=" + force);
  if (version === n) lib.value = result;
}
function reconcile() {
  const f = lib.value.feeds.find((x) => x.id === props.feed);
  emit("choose", group(f?.category || props.currentGroup || 0), f);
}
async function run(fn: () => Promise<void>) {
  if (busy.value) return;
  busy.value = true;
  problem.value = "";
  note.value = "";
  try {
    await fn();
  } catch (e) {
    problem.value = (e as Error).message;
  } finally {
    busy.value = false;
  }
}
onMounted(() => run(() => sync()));
watch(
  () => props.counts,
  () => {
    if (!busy.value)
      void sync(true).catch(() => {
        problem.value = "Refresh subscriptions to check totals.";
      });
  },
);
function open(name: string, item?: Group | Subscription) {
  if (busy.value) return;
  tab.value = name;
  editing.value = item?.id || 0;
  title.value = item?.title || "";
  hidden.value = !!item?.hidden;
  const f = item && "category" in item ? item : undefined;
  url.value = f?.url || "";
  category.value =
    f?.category || props.currentGroup || lib.value.categories[0]?.id || 0;
  disabled.value = !!f?.disabled;
  dest.value = 0;
  choices.value = [];
  selected.value = [];
  preview.value = undefined;
  xml.value = "";
  problem.value = "";
  note.value = "";
  if (!dialog.value?.open) dialog.value?.showModal();
}
defineExpose({ open });
function change(action: string, id = 1, data: object = {}) {
  return run(async () => {
    const r = await accountApi<{ message?: string; choices?: Choice[] }>(
      "manage/library/" + action + "/" + id,
      data,
    );
    if (r.choices) {
      choices.value = r.choices;
      note.value = r.choices.length
        ? "Choose a feed below."
        : "No supported feeds found.";
      return;
    }
    await sync(true);
    reconcile();
    selected.value = [];
    editing.value = 0;
    tab.value = action.includes("category") ? "Categories" : "Feeds";
    title.value = "";
    hidden.value = false;
    dest.value = 0;
    note.value = r.message || "Saved";
  });
}
function remove(item: Group | Subscription) {
  const feed = "category" in item;
  if (
    window.confirm(
      feed
        ? "Unsubscribe from " +
            item.title +
            "? This removes its articles from Miniflux."
        : "Move any feeds to the selected destination and delete " +
            item.title +
            "?",
    )
  )
    void change(feed ? "unsubscribe" : "delete-category", item.id, {
      confirm: item.id,
      category: feed ? undefined : dest.value || undefined,
    });
}
function readFile(e: Event) {
  const file = (e.target as HTMLInputElement).files?.[0];
  preview.value = undefined;
  xml.value = "";
  if (file)
    void run(async () => {
      if (file.size > 524288) throw Error("Maximum file size is 512 KiB.");
      xml.value = await file.text();
      preview.value = await accountApi<Preview>("manage/import", {
        xml: xml.value,
      });
    });
}
function commit() {
  return run(async () => {
    if (!preview.value) return;
    const token = preview.value.confirm;
    preview.value = undefined;
    const r = await accountApi<{ message: string }>("manage/import", {
      xml: xml.value,
      confirm: token,
    });
    await sync(true);
    reconcile();
    note.value = r.message;
  });
}
function download() {
  return run(async () => {
    const r = await accountApi<{ xml: string; excluded: number }>(
      "manage/export",
    );
    const a = document.createElement("a");
    a.href = URL.createObjectURL(
      new Blob([r.xml], { type: "application/xml" }),
    );
    a.download = "subscriptions.opml";
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 1000);
    note.value = r.excluded + " private or unsupported addresses excluded.";
  });
}
</script>
<template>
  <div class="tree-head">
    <small>CATEGORIES</small
    ><button
      title="Add subscription"
      aria-label="Add subscription"
      :disabled="blocked"
      @click="open('Subscribe')"
    >
      <Plus /></button
    ><button
      title="Manage subscriptions"
      aria-label="Manage subscriptions"
      :disabled="blocked"
      @click="open('Feeds')"
    >
      <Settings2 />
    </button>
  </div>
  <button
    :disabled="blocked"
    :aria-pressed="!inactive && !props.currentGroup"
    @click="emit('choose')"
  >
    <Folder />All categories
  </button>
  <slot />
  <template v-for="c in lib.categories" :key="c.id">
    <div class="branch">
      <button
        :aria-label="'Toggle ' + c.title"
        :aria-expanded="expanded.includes(c.id)"
        @click="toggle(c.id)"
      >
        <ChevronRight /></button
      ><button
        :disabled="blocked"
        :aria-pressed="!inactive && props.currentGroup === c.id && !feed"
        @click="emit('choose', c)"
      >
        {{ c.title }}<sup v-if="counts?.[c.id]">{{ counts[c.id] }}</sup>
      </button>
    </div>
    <template v-if="expanded.includes(c.id)"
      ><button
        class="leaf"
        v-for="f in lib.feeds.filter((x) => x.category === c.id)"
        :key="f.id"
        :title="f.title"
        :aria-pressed="!inactive && feed === f.id"
        :disabled="blocked"
        @click="emit('choose', c, f)"
      >
        <span>{{ f.title }}</span><sup v-if="f.unread">{{ f.unread }}</sup>
      </button></template
    >
  </template>
  <p v-if="problem && !dialog?.open" role="alert">{{ problem }}</p>
  <Teleport to="body"
    ><dialog
      ref="dialog"
      class="account manage"
      aria-label="Manage library"
      @close="
        tab = 'Feeds';
        xml = '';
        preview = undefined;
      "
      @keydown.stop
      @cancel="busy && $event.preventDefault()"
    >
      <div class="line">
        <h2>My library</h2>
        <small v-if="staged">Live review · Changes sync to Miniflux</small>
        <button
          aria-label="Close library"
          :disabled="busy"
          @click="dialog?.close()"
        >
          <X />
        </button>
      </div>
      <fieldset :disabled="busy">
        <div class="management-actions">
          <button
            v-for="t in ['Feeds', 'Subscribe', 'Categories', 'OPML', 'Account']"
            :key="t"
            :aria-pressed="tab === t"
            @click="open(t)"
          >
            {{ t }}</button><button
            title="Reload subscriptions"
            aria-label="Reload subscriptions"
            @click="
              run(async () => {
                await sync(true);
                reconcile();
              })
            "
          >
            <RefreshCw />
          </button>
        </div>
        <p role="status">{{ busy ? "Working…" : note }}</p>
        <p v-if="problem" role="alert">{{ problem }}</p>
        <template v-if="tab === 'Feeds'">
          <div class="management-actions">
            <input
              type="search"
              placeholder="Search subscriptions"
              aria-label="Search subscriptions"
              v-model="query"
            /><select aria-label="Feed status" v-model="filter">
              <option
                v-for="v in ['All', 'Errors', 'Disabled', 'Hidden']"
                :key="v"
              >
                {{ v }}
              </option></select
            ><button @click="change('refresh-all')">
              Refresh eligible feeds
            </button>
          </div>
          <div v-if="selected.length" class="management-actions">
            <select v-model="dest" aria-label="Move to">
              <option :value="0">Move to…</option>
              <option v-for="c in lib.categories" :key="c.id" :value="c.id">
                {{ c.title }}
              </option></select
            ><button
              :disabled="!dest"
              @click="change('move', 1, { ids: selected, category: dest })"
            >
              Move {{ selected.length }} selected
            </button>
          </div>
          <p v-if="!feeds.length">No matching subscriptions.</p>
          <div v-for="f in feeds" :key="f.id" class="line">
            <input
              type="checkbox"
              :aria-label="'Select ' + f.title"
              v-model="selected"
              :value="f.id"
            />
            <div class="grow">
              <strong>{{ f.title }}</strong> <sup>{{ f.unread }}</sup><small
                >{{ group(f.category)?.title }}
                {{ f.disabled ? " · Disabled" : ""
                }}{{ f.hidden ? " · Hidden" : "" }} ·
                {{
                  f.checked
                    ? new Date(f.checked).toLocaleString()
                    : "Not checked yet"
                }}</small
              ><small v-if="f.errors" class="warn"
                >{{ f.errors }} errors · {{ f.error }}</small
              >
            </div>
            <button
              :aria-label="'Refresh ' + f.title"
              title="Refresh"
              @click="change('refresh', f.id)"
            >
              <RefreshCw /></button
            ><button
              :aria-label="'Edit ' + f.title"
              title="Edit"
              @click="open('Subscribe', f)"
            >
              <Pencil /></button
            ><button
              :aria-label="'Unsubscribe ' + f.title"
              title="Unsubscribe"
              @click="remove(f)"
            >
              <Trash2 />
            </button>
          </div>
        </template>
        <form
          v-else-if="tab === 'Subscribe'"
          @submit.prevent="
            change(
              editing ? 'edit-feed' : 'subscribe',
              editing || 1,
              editing
                ? { url: url || undefined, title, category, disabled, hidden }
                : { url, title: title || undefined, category },
            )
          "
        >
          <label
            >Feed or website URL<input
              type="url"
              :required="!editing"
              v-model="url"
              placeholder="https://news.example.invalid/feed"
          /></label>
          <button
            v-if="!editing"
            type="button"
            @click="change('discover', 1, { url })"
          >
            Discover feeds
          </button>
          <button
            type="button"
            v-for="x in choices"
            :key="x.url"
            @click="
              url = x.url;
              title = x.title;
              choices = [];
            "
          >
            {{ x.title }} · {{ x.type }} · {{ x.url }}
          </button>
          <label
            >Feed title<input
              v-model="title"
              :required="!!editing"
              maxlength="180"
          /></label>
          <label
            >Category<select v-model="category">
              <option v-for="c in lib.categories" :key="c.id" :value="c.id">
                {{ c.title }}
              </option>
            </select></label
          >
          <template v-if="editing"
            ><label
              ><input type="checkbox" v-model="disabled" /> Disable
              updates</label
            ><label
              ><input type="checkbox" v-model="hidden" /> Hide from global
              views</label
            ></template
          >
          <button class="primary">
            {{ editing ? "Save feed" : "Subscribe to feed" }}
          </button>
        </form>
        <template v-else-if="tab === 'Categories'">
          <form
            @submit.prevent="
              change(editing ? 'edit-category' : 'new-category', editing || 1, {
                title,
                hidden,
              })
            "
          >
            <label
              >Category name<input required v-model="title" maxlength="180"
            /></label>
            <label
              ><input type="checkbox" v-model="hidden" /> Hide from global
              views</label
            ><button class="primary">
              {{ editing ? "Save category" : "Add category" }}
            </button>
            <template v-if="editing"
              ><label
                >Before deleting, move feeds to<select v-model="dest">
                  <option :value="0">No feeds to move</option>
                  <option
                    v-for="g in lib.categories.filter((x) => x.id !== editing)"
                    :key="g.id"
                    :value="g.id"
                  >
                    {{ g.title }}
                  </option>
                </select></label
              ><button type="button" @click="remove(group(editing)!)">
                Delete category
              </button></template
            >
          </form>
          <div v-for="g in lib.categories" :key="g.id" class="line">
            <span class="grow"
              >{{ g.title }} ·
              {{ lib.feeds.filter((x) => x.category === g.id).length }} feeds
              {{ g.hidden ? " · Hidden" : "" }}</span
            ><button @click="open('Categories', g)">Edit {{ g.title }}</button>
          </div>
        </template>
        <template v-else-if="tab === 'OPML'"
          ><p>
            Preview up to 500 feeds (512 KiB). Reopen a file to resume an
            interrupted import. Existing feeds are skipped.
          </p>
          <input
            aria-label="Preview OPML"
            type="file"
            accept=".opml,.xml"
            @click="($event.target as HTMLInputElement).value = ''"
            @change="readFile"
          />
          <template v-if="preview"
            ><p>
              {{ preview.resuming ? "Resume · " : "" }}{{ preview.new }} new ·
              {{ preview.categories }} new categories ·
              {{ preview.duplicates }} duplicates ·
              {{ preview.invalid }} invalid
            </p>
            <button class="primary" :disabled="!preview.new" @click="commit">
              Confirm import
            </button>
            <div v-for="row in preview.preview" :key="row.url" class="line">
              {{ row.category || lib.categories[0]?.title }} · {{ row.title }} ·
              {{ row.url }}
            </div></template
          >
          <button @click="download">Export my public feeds</button></template
        >
        <People v-else />
      </fieldset></dialog
  ></Teleport>
</template>
