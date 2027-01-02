<script setup lang="ts">
import LibraryManager, { type Subscription } from "./LibraryManager.vue";
import { managementVersion, management, playbackReview } from "./account";
const manager = ref<InstanceType<typeof LibraryManager>>();
const feed = ref<Subscription>();
import AccountMenu from "./AccountMenu.vue";
import { deployed, multi, deviceHeaders } from "./account";
import SearchTree from "./SearchTree.vue";
const searchTree = ref<InstanceType<typeof SearchTree>>();
const search = ref("");
function searchHistory(query: string) {
  showingFailures.value = false;
  category.value = undefined;
  feed.value = undefined;
  view.value = views[1];
  search.value = query;
  window.scrollTo(0, 0);
  void load();
}
import FailedTranslations from "./FailedTranslations.vue";
const failures = ref<InstanceType<typeof FailedTranslations>>();
const meaninglessList = ref<InstanceType<typeof FailedTranslations>>();
const showingMeaningless = ref(false),
  meaninglessCount = ref(0);
const showingFailures = ref(false),
  failureCount = ref(0);
function openFailures(stubs = false) {
  showingMeaningless.value = stubs;
  menu.value = false;
  showingFailures.value = true;
  window.scrollTo(0, 0);
}
function resolvedFailure(id: number) {
  if (tr.value?.rows[id]) {
    delete tr.value.errors[id];
    void tr.value.refresh([id]).catch(() => {});
  }
}
import TranslationPanel from "./TranslationPanel.vue";
import {
  FileQuestion,
  Languages,
  LoaderCircle,
  Play,
  ChevronDown,
  ListMusic,
} from "@lucide/vue";
import { localTime } from "./feed";
import AudioPanel from "./AudioPanel.vue";
import ArticleActions from "./ArticleActions.vue";
import { useEntryActions } from "./useEntryActions";
import {
  nextTick,
  ref,
  onMounted,
  onUnmounted,
  computed,
  watchEffect,
} from "vue";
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
const playOptions = ref(false);
const audioEnabled = ref(false),
  audio = ref<InstanceType<typeof AudioPanel>>();
const live = ref(false);
const writeMode = ref("");
const targetId = ref<number>();
function canEdit(item: Entry) {
  return (
    editable.value &&
    (!live.value ||
      (!!identity.value &&
        (writeMode.value === "interactive" ||
          (writeMode.value === "verification" && item.id === targetId.value))))
  );
}
const modeLabel = computed(() =>
  !editable.value
    ? "Read only"
    : !live.value
      ? "Sample edits"
      : writeMode.value === "verification"
        ? "Test writes"
        : "Interactive",
);

const mandarin = ref(false);
const translated = ref(false),
  tr = ref<InstanceType<typeof TranslationPanel>>();
type AudioSupport = {
  mandarin?: boolean;
  translation?: boolean;
  audio?: boolean;
  api_version?: number;
  capabilities?: Record<string, boolean>;
};
const audioMismatch = ref(false);
function configureAudio(info: AudioSupport) {
  translated.value = !!info.translation;
  mandarin.value = !!info.mandarin;
  const compatible =
    info.api_version === 2 &&
    [
      "audio",
      "audio_preparation",
      "batch_regeneration",
      "audio_diagnostics",
    ].every((feature) => info.capabilities?.[feature] === true);
  audioMismatch.value = !!info.audio && !compatible;
  audioEnabled.value = !!info.audio && compatible;
}
type Identity = AudioSupport & {
  account: string;
  version: string;
  remaining: number;
};
const identity = ref<Identity>();
let expiry: number | undefined;
let expiresAt = 0;
function expireAfter(seconds: number) {
  clearTimeout(expiry);
  expiresAt = Date.now() + seconds * 1000;
  expiry = window.setTimeout(
    () => {
      if (Date.now() >= expiresAt) expire();
      else expireAfter((expiresAt - Date.now()) / 1000);
    },
    Math.min(2000000000, seconds * 1000),
  );
}
function expire() {
  if (deployed) {
    location.reload();
    return;
  }
  clear();
  error.value = "Session expired. Sign in again.";
}
const preview = ref(false),
  diagnostics = ref<HTMLDialogElement>();
const lastRefresh = ref(""),
  latency = ref<number>(),
  connection = ref("Waiting"),
  freshness = ref("");
const sourceName = computed(() =>
  live.value ? "Live" : preview.value ? "Mock API" : "Sample data",
);
const badge = computed(() =>
  pending.value
    ? "Synchronizing…"
    : uncertain.size
      ? "State uncertain"
      : connection.value === "Unavailable" ||
          connection.value === "Authentication failed"
        ? connection.value
        : live.value
          ? "Live · " + modeLabel.value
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
const {
  lastWrite,
  resultLabel,
  historyOk,
  perform,
  completed,
  pending,
  notice,
  uncertain,
  slow,
  cancelCounts,
  resume,
  reset,
} = useEntryActions(api, counts, signed, editable, busy, () => ({
  live: live.value,
  category: category.value?.id,
  target: targetId.value,
  autoRead:
    !live.value || (!!identity.value && writeMode.value === "interactive"),
  find: (id: number) => entries.value.find((item) => item.id === id),
}));
const blocked = computed(() => busy.value || !!pending.value);
type StarterRefresh = "requested" | "unconfirmed";
const welcome = ref<StarterRefresh | "waiting">();
let arrivalTimer: number | undefined;
function stopWelcome() {
  clearInterval(arrivalTimer);
  welcome.value = undefined;
}
function startWelcome(state: StarterRefresh) {
  stopWelcome();
  welcome.value = state;
  const until = Date.now() + 60000;
  arrivalTimer = window.setInterval(() => {
    if (Date.now() >= until) {
      clearInterval(arrivalTimer);
      welcome.value = "waiting";
    } else if (
      !document.hidden && location.pathname === "/" && !blocked.value &&
      !error.value && !showingFailures.value && !document.querySelector("dialog[open]")
    ) {
      void load();
    }
  }, 5000);
}
// Rows removed from the screen still occupy source offsets in All/Starred.
let retiredMatches = 0;
const offset = computed(
  () => entries.value.filter((item) => matches(item, view.value.id)).length,
);
const selected = ref<number>();
const preparationRevision = ref(0);
function syncPrepared() {
  if (!signed.value || !mandarin.value) return;
  preparationRevision.value++;
  const ids = entries.value.map((i) => i.id);
  for (let i = 0; i < ids.length; i += 100)
    void tr.value?.refresh(ids.slice(i, i + 100)).catch(() => {});
}
const prepared = ref<{ id: number; en: boolean; text: boolean; zh: boolean }>();
watchEffect((stop) => {
  void preparationRevision.value;
  const id = selected.value;
  prepared.value = undefined;
  if (!id || !mandarin.value || !signed.value) return;
  let active = true;
  const timer = window.setTimeout(async () => {
    try {
      const [row] = await api<NonNullable<typeof prepared.value>[]>(
        "preparation/readiness",
        { ids: [id] },
      );
      if (active) prepared.value = row;
    } catch {
      /* The dashboard reports preparation errors. */
    }
  }, 220);
  stop(() => {
    active = false;
    clearTimeout(timer);
  });
});
const hasMore = ref(false);
watchEffect(() => {
  document.title = signed.value
    ? showingFailures.value
      ? (showingMeaningless.value ? "Meaningless" : "Failed translations") +
        " · News Intelligence Reader"
      : title(counts.value, view.value.id, category.value, feed.value)
    : "News Intelligence Reader";
});
let generation = 0;
let retry: () => void;
function clear() {
  stopWelcome();
  search.value = "";
  showingFailures.value = false;
  failureCount.value = 0;
  meaninglessCount.value = 0;
  showingMeaningless.value = false;
  translated.value = false;
  generation++;
  reset();
  live.value = false;
  writeMode.value = "";
  targetId.value = undefined;
  clearTimeout(expiry);
  expiresAt = 0;
  identity.value = undefined;
  help.value?.close();
  lost.value = false;
  preview.value = false;
  lastRefresh.value = "";
  latency.value = undefined;
  queueExtra.value = undefined;
  retiredMatches = 0;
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
          signal:
            signal ??
            AbortSignal.timeout(path.startsWith("mandarin/") ? 40000 : 20000),
          headers: {
            "Content-Type": "application/json",
            "X-Reader": "1",
            ...deviceHeaders(),
          },
          body: JSON.stringify(body),
        }
      : {
          headers: deviceHeaders(),
          signal: signal ?? AbortSignal.timeout(20000),
        },
  );
  if (!res.ok) {
    const reason =
      (await res.json().catch(() => null))?.detail || "Reader unavailable";
    if (multi && res.status === 401) location.reload();
    if (res.status === 401 && signed.value && !signal?.aborted) {
      clear();
      error.value = reason;
    }
    throw Error(reason);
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
    const session = await api<
      AudioSupport & {
        editable: boolean;
        writeMode?: string;
        target?: number | null;
        source: string;
        remaining?: number;
        starterRefresh?: StarterRefresh;
      }
    >(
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
    configureAudio(session);
    live.value = session.source === "live";
    if (live.value) expireAfter(session.remaining ?? 28800);
    preview.value = session.source === "preview";
    writeMode.value = session.writeMode ?? "";
    targetId.value = session.target ?? undefined;
    editable.value = !preview.value && session.editable;
    signed.value = true;
    if (session.starterRefresh) startWelcome(session.starterRefresh);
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

const lost = ref(false);
function beginning() {
  lost.value = false;
  window.scrollTo(0, 0);
}
function anchor() {
  const rows = Array.from(
    document.querySelectorAll("article:not(.queue-extra)"),
  );
  const visible = (el: Element) =>
    el.getBoundingClientRect().bottom >
      (document.querySelector(".live-toolbar")?.getBoundingClientRect()
        .bottom ?? 0) && el.getBoundingClientRect().top < innerHeight;
  const focused = entries.value.findIndex((e) => e.id === selected.value);
  const index =
    rows[focused] && visible(rows[focused]) ? focused : rows.findIndex(visible);
  if (index < 0) return;
  return {
    index,
    id: entries.value[index].id,
    top: rows[index].getBoundingClientRect().top,
  };
}
const queueExtra = ref<Entry>();
async function turnPage(
  played: ReadonlySet<number>,
  seen: ReadonlySet<number>,
  refill: boolean,
  current: () => boolean,
) {
  const original = scope;
  const valid = () => signed.value && current() && scope === original;
  const deadline = Date.now() + 25000;
  // Let the last automatic read settle before computing the next unread offset.
  await nextTick();
  while (valid() && blocked.value && Date.now() < deadline)
    await new Promise((resolve) => setTimeout(resolve, 60));
  if (!valid()) return [];
  if (blocked.value) throw Error("Still synchronizing. Retry Play All.");
  const remaining = () =>
    entries.value.filter(
      (row) => !seen.has(row.id) && matches(row, view.value.id),
    );
  while (refill && !remaining().length && hasMore.value && valid()) {
    const count = entries.value.length + retiredMatches;
    await load(true);
    if (!valid()) return [];
    if (
      error.value ||
      (entries.value.length + retiredMatches <= count && hasMore.value)
    )
      throw Error("Could not load the next page. Retry Play All.");
  }
  const next = refill ? remaining() : [];
  if (refill && !next.length) return [];
  const previous = entries.value.length;
  entries.value = entries.value.filter((row) => {
    if (
      !played.has(row.id) ||
      uncertain.has(row.id) ||
      row.id === detail.value?.id
    )
      return true;
    if (matches(row, view.value.id)) retiredMatches++;
    return false;
  });
  total.value -= previous - entries.value.length;
  if (selected.value && !entries.value.some((row) => row.id === selected.value))
    selected.value = undefined;
  return next;
}
async function reveal(id: number, current: () => boolean, ahead = false) {
  const original = scope;
  const valid = () => signed.value && original === scope && current();
  const loaded = () => entries.value.some((row) => row.id === id);
  const deadline = Date.now() + 20000;
  for (let i = 0; i < (ahead ? 1 : 17) && valid() && hasMore.value; i++) {
    if (loaded()) return;
    // A completion can still be confirming the previous article at a page boundary.
    while (blocked.value && valid() && Date.now() < deadline) {
      if (ahead) return;
      await new Promise((resolve) => setTimeout(resolve, 60));
    }
    if (!valid() || loaded() || blocked.value || !hasMore.value) return;
    const count = entries.value.length + retiredMatches;
    await load(true);
    if (entries.value.length + retiredMatches <= count) break;
  }
  // Keep a recovered queue item independent of filtered offsets and unread counts.
  if (
    !ahead &&
    valid() &&
    !loaded() &&
    !blocked.value &&
    queueExtra.value?.id !== id
  ) {
    try {
      const item = await api<Entry>(
        "entries/" + id,
        undefined,
        "GET",
        AbortSignal.timeout(10000),
      );
      if (valid() && item.id === id && !loaded()) queueExtra.value = item;
    } catch {
      /* The player exposes its outside-list warning. */
    }
  }
}
async function load(append = false, force = false) {
  if (pending.value) return;
  if (welcome.value && (category.value || feed.value || search.value || view.value.id !== "unread"))
    stopWelcome();
  cancelCounts();
  const current = ++generation;
  const nextScope = search.value
    ? "search:" + search.value
    : view.value.id +
      "-" +
      (category.value?.id ?? 0) +
      (feed.value ? "-" + feed.value.id : "");
  const same = scope === nextScope;
  const position = force && same && !append ? anchor() : undefined;
  const start = performance.now();
  menu.value = false;
  busy.value = true;
  error.value = "";
  notice.value = "";
  if (!same) {
    queueExtra.value = undefined;
    lost.value = false;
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
    offset: String(append ? retiredMatches + offset.value : 0),
  });
  if (position)
    query.set(
      "limit",
      String(
        Math.min(90, Math.max(30, entries.value.length, position.index + 10)),
      ),
    );
  if (search.value) query.set("search", search.value);
  const counterQuery = new URLSearchParams({ refresh: String(force || !!welcome.value) });
  if (category.value) {
    query.set("category", String(category.value.id));
    if (feed.value) query.set("feed", String(feed.value.id));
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
    if (live.value && (!identity.value || force)) {
      const info = await read<Identity>(
        deployed && force ? "connection?refresh=true" : "connection",
      );
      if (current !== generation) return;
      identity.value = info;
      configureAudio(info);
      expireAfter(info.remaining);
    }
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
      (!page.omitted && !page.items.length && page.offset < page.total) ||
      (append &&
        !page.omitted &&
        next.length === entries.value.length &&
        page.offset < page.total)
    )
      throw Error("Page unavailable. Refresh the list.");
    if (search.value) searchTree.value?.remember(search.value, page.total);
    scope = nextScope;
    categories.value = cats;
    counts.value = latest;
    entries.value = next;
    if (next.length && welcome.value) stopWelcome();
    if (!append) {
      lost.value = !!position && !next.some((item) => item.id === position.id);
      selected.value = lost.value ? undefined : position?.id;
      if (category.value)
        category.value =
          cats.find((c) => c.id === category.value?.id) ?? category.value;
    }
    if (!append) retiredMatches = 0;
    retiredMatches += page.omitted ?? 0;
    if (page.omitted) {
      void meaninglessList.value?.refresh(true);
      void failures.value?.refresh(true);
    }
    const cursor = retiredMatches + offset.value;
    total.value = page.total + entries.value.length - cursor;
    hasMore.value = cursor < page.total;
    if (live.value && editable.value) historyOk.value = page.historyAvailable;
    if ((!live.value || editable.value) && !page.historyAvailable)
      notice.value = "Activity history unavailable.";
    connection.value = "Connected";
    if (!append) lastRefresh.value = new Date().toISOString();
    freshness.value = "";
    latency.value = Math.round(performance.now() - start);
    if (!latest || Object.values(latest.categories).some((n) => n === null)) {
      notice.value = "Some unread counts are unavailable.";
      connection.value = "Partial results";
    }

    if (position) {
      await nextTick();
      const index = next.findIndex((item) => item.id === position.id);
      const el = document.querySelectorAll("article:not(.queue-extra)")[index];
      if (el && current === generation)
        window.scrollBy(0, el.getBoundingClientRect().top - position.top);
    }
  } catch (e) {
    if (current === generation) {
      if (live.value && force) identity.value = undefined;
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
function closeDetail() {
  detail.value = undefined;
  if (!signed.value) return;
  const index = entries.value.findIndex((item) => item.id === selected.value);
  const target =
    document.querySelectorAll<HTMLButtonElement>("article h2 button")[index];
  target?.focus({ preventScroll: true });
  target?.scrollIntoView({ block: "nearest" });
}
function adjacent(direction: number) {
  const index = entries.value.findIndex((e) => e.id === detail.value?.id);
  return entries.value[index + direction];
}
function navigate(direction: number) {
  const item = adjacent(direction);
  if (item) void open(item);
}
async function open(item: Entry) {
  if (blocked.value) return;
  const current = ++generation;
  busy.value = true;
  error.value = "";
  const timer = window.setTimeout(() => {
    if (current !== generation) return;
    generation++;
    busy.value = false;
    failed("Timeout");
    error.value = "Article request timed out.";
    retry = () => open(item);
  }, 25000);
  try {
    const result = await api<Entry>("entries/" + item.id);
    if (current === generation) {
      selected.value = item.id;
      Object.assign(item, result);
      detail.value = item;
      if ((!live.value || editable.value) && !result.historyAvailable)
        notice.value = "Activity history unavailable.";
      if (!dialog.value?.open) dialog.value?.showModal();
      dialog.value?.scrollTo(0, 0);
    }
  } catch (e) {
    if (current === generation) {
      error.value = message(e);
      failed(error.value);
      retry = () => open(item);
    }
  } finally {
    clearTimeout(timer);
    if (current === generation) busy.value = false;
  }
}
const help = ref<HTMLDialogElement>();
const keys = computed(() => [
  ...(management ? [["/", "Search article history"]] : []),
  ...(translated.value
    ? [
        ["T", "Translate or toggle translation"],
        ["Shift + T", "Translation history and regeneration"],
        ["B", "Cycle reading language"],
        ["Alt + T", "Prepare translations"],
      ]
    : []),
  ["J", "Next article"],
  ["K", "Previous article"],
  ["Enter", "Open the focused headline"],
  ["N", "Next loaded article in detail"],
  ["P", "Previous loaded article in detail"],
  ["M", "Mark as read or unread"],
  ["S", "Star or unstar"],
  ["O", "Open original in a new tab"],
  ["Esc", "Close article or shortcut help"],
]);
function key(event: KeyboardEvent) {
  if (multi && location.pathname === "/admin") return;
  if (
    event.key === "/" &&
    searchTree.value &&
    shortcuts.value &&
    !blocked.value &&
    !event.repeat &&
    !event.isComposing &&
    !event.ctrlKey &&
    !event.altKey &&
    !event.metaKey &&
    !event.shiftKey &&
    !document.querySelector("dialog[open]") &&
    !(event.target as HTMLElement).closest(
      "input,textarea,select,[contenteditable]",
    )
  ) {
    event.preventDefault();
    searchTree.value.open();
    return;
  }
  if (showingFailures.value) return;
  if (document.querySelector("dialog.account[open]")) return;
  if (help.value?.open || audio.value?.opened()) return;
  if (
    mandarin.value &&
    signed.value &&
    shortcuts.value &&
    audio.value?.active &&
    event.altKey &&
    !event.ctrlKey &&
    !event.metaKey &&
    !event.shiftKey &&
    !event.repeat &&
    !event.isComposing &&
    !dialog.value?.open &&
    !menu.value &&
    !diagnostics.value?.open &&
    ["j", "k"].includes(event.key.toLowerCase()) &&
    !(event.target as HTMLElement).closest(
      "input,textarea,select,[contenteditable]",
    )
  ) {
    event.preventDefault();
    audio.value.languageStep(event.key.toLowerCase() === "j" ? 1 : -1);
    return;
  }
  if (
    tr.value &&
    signed.value &&
    shortcuts.value &&
    !menu.value &&
    !diagnostics.value?.open &&
    !event.ctrlKey &&
    !event.metaKey &&
    !event.repeat &&
    !event.isComposing &&
    !(event.target as HTMLElement).closest(
      "input,textarea,select,[contenteditable]",
    ) &&
    tr.value.key(event, detail.value?.id ?? selected.value)
  )
    return;
  if (
    !signed.value ||
    !shortcuts.value ||
    event.altKey ||
    event.ctrlKey ||
    event.metaKey ||
    (event.shiftKey &&
      !(
        audio.value &&
        ["p", "j", "k", "q", "x", " "].includes(event.key.toLowerCase())
      )) ||
    event.isComposing
  )
    return;
  const target = event.target as HTMLElement;
  if (target.closest("input,textarea,select,[contenteditable]")) return;
  const k = event.key.toLowerCase();
  const modal = dialog.value?.open;
  if (menu.value || diagnostics.value?.open) return;
  if (!modal && playOptions.value && k === "escape") {
    playOptions.value = false;
    return;
  }
  if (
    !modal &&
    audio.value &&
    !event.repeat &&
    audio.value.shortcut(k, event.shiftKey)
  ) {
    event.preventDefault();
    return;
  }
  if (event.shiftKey && k === " " && audio.value && event.repeat) {
    event.preventDefault();
    return;
  }
  if (event.shiftKey && k !== "p") return;
  if (
    k === " " &&
    audio.value?.active &&
    (!target.closest("button,a,audio") ||
      target.closest("article h2 button,.voice-action"))
  ) {
    event.preventDefault();
    if (!event.repeat) audio.value.toggle();
    return;
  }
  if (blocked.value || event.repeat) return;
  if (!modal && audio.value?.active && k === "escape") {
    audio.value.stop();
    return;
  }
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
  if (k === "p" && audio.value && (!modal || event.shiftKey)) {
    event.preventDefault();
    void audio.value.run(item.id, event.shiftKey);
    return;
  }
  if (k === "enter" && !modal && !target.closest("button,a")) void open(item);
  if (modal && (k === "n" || k === "p")) navigate(k === "n" ? 1 : -1);
  if (canEdit(item) && (k === "s" || k === "m")) {
    event.preventDefault();
    void perform(item, k === "s" ? "star" : "status");
  }
  if (k === "o" && item.originalUrl)
    window.open(item.originalUrl, "_blank", "noopener,noreferrer");
}
async function recover() {
  if (expiresAt && Date.now() >= expiresAt) return expire();
  resume();
  if (document.hidden || blocked.value) return;
  if (
    (live.value || preview.value) &&
    lastRefresh.value &&
    Date.now() - Date.parse(lastRefresh.value) > 300000
  )
    freshness.value =
      "Last refreshed " +
      localTime(lastRefresh.value) +
      ". Refresh for current results.";
  for (const entry of entries.value) {
    if (canEdit(entry) && uncertain.has(entry.id))
      await perform(entry, "state");
  }
}
onMounted(() => {
  void auth("session");
  document.addEventListener("keydown", key);
  document.addEventListener("visibilitychange", recover);
  window.addEventListener("online", recover);
});
onUnmounted(() => {
  stopWelcome();
  clearTimeout(expiry);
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
    <Newspaper class="brand" />
    <strong>
      News Intelligence Reader
      <small class="reader-version" title="Reader version">{{
        management ? managementVersion : multi ? "v3G.17" : "v3F.15"
      }}</small>
    </strong>
    <AudioPanel
      v-if="signed && audioEnabled"
      ref="audio"
      @prepared="syncPrepared"
      :completed="completed"
      :sample="!live"
      :mandarin="mandarin"
      :translated-audio="(id: number) => tr?.refresh([id]).catch(() => {})"
      :items="entries"
      :turn-page="turnPage"
      :reveal="reveal"
      :search="search"
      :view="view.id"
      :feed="feed?.id"
      :category="category?.id"
      :selected="selected"
      :api="api"
    />
    <AccountMenu @manage="manager?.open('Account')" v-if="multi && signed" />
    <button
      v-else-if="signed"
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
        live && busy
          ? "Refreshing…"
          : connection === "Reconnecting"
            ? "Reconnecting…"
            : badge
      }}</button><span v-else class="ml-auto"></span>
    <button
      v-if="signed && !multi"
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
        :aria-pressed="!showingFailures && !search && v.id === view.id"
        @click="
          showingFailures = false;
          search = '';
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
      <SearchTree
        v-if="management"
        ref="searchTree"
        :active="showingFailures ? '' : search"
        :blocked="blocked"
        @choose="searchHistory"
      />
      <LibraryManager
        v-if="management"
        ref="manager"
        :blocked="blocked"
        :counts="counts?.categories"
        :inactive="showingFailures || !!search"
        :current-group="category?.id"
        :feed="feed?.id"
        @choose="
          (c, f) => {
            showingFailures = false;
            search = '';
            category = c;
            feed = f;
            load(false, true);
          }
        "
      >
        <button
          v-if="translated"
          :disabled="blocked"
          :aria-pressed="showingFailures && !showingMeaningless"
          @click="openFailures()"
        >
          <Languages />Failed translations<sup v-if="failureCount">{{
            failureCount
          }}</sup>
        </button>
        <button
          v-if="translated"
          :disabled="blocked"
          :aria-pressed="showingFailures && showingMeaningless"
          @click="openFailures(true)"
        >
          <FileQuestion />Meaningless<sup v-if="meaninglessCount">{{
            meaninglessCount
          }}</sup>
        </button>
      </LibraryManager>
      <template v-else
        ><small>CATEGORIES</small>
        <button
          :disabled="blocked"
          :aria-pressed="!showingFailures && !category"
          @click="
            showingFailures = false;
            category = undefined;
            load();
          "
        >
          <Folder />All categories
        </button>
        <button
          v-if="translated"
          :disabled="blocked"
          :aria-pressed="showingFailures && !showingMeaningless"
          @click="openFailures()"
        >
          <Languages />Failed translations<sup v-if="failureCount">{{
            failureCount
          }}</sup>
        </button>

        <button
          v-if="translated"
          :disabled="blocked"
          :aria-pressed="showingFailures && showingMeaningless"
          @click="openFailures(true)"
        >
          <FileQuestion />Meaningless<sup v-if="meaninglessCount">{{
            meaninglessCount
          }}</sup>
        </button>
        <button
          v-for="c in categories"
          :key="c.id"
          :disabled="blocked"
          :aria-pressed="!showingFailures && category?.id === c.id"
          @click="
            showingFailures = false;
            search = '';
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
      </template>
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
      <p v-if="writeMode === 'verification'" class="meta">
        M and S apply only to the approved test article.
      </p>
      <p v-if="!editable" class="meta">
        M and S are unavailable in read-only mode.
      </p>
      <dl>
        <div
          v-for="[keyName, action] in audioEnabled
            ? [
                ...keys,
                ...(mandarin
                  ? [['Alt + J / K', 'Next / previous language']]
                  : []),
                ['P (list)', 'Play or pause narration'],
                ['Shift + P', 'Regenerate narration'],
                ['Space', 'Pause or resume on a focused headline or page'],
                ['Shift + Space', 'Play all matching articles'],
                ['Shift + J / K', 'Next / previous queued article'],
                ['← / →', 'Seek five seconds'],
                ['Q', 'Toggle listening queue'],
                ['Shift + Q', 'Append focused article'],
                ['Shift + X', 'Stop playback and clear queue'],
                ['L', 'Locate playing article'],
                ['Esc (list)', 'Close queue or stop narration'],
              ]
            : keys"
          :key="keyName"
        >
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
      <p v-if="live" class="meta">Live Reader. {{ freshness }}</p>
      <p v-else class="meta">
        Synthetic articles only. No live Miniflux connection.
      </p>
      <dl class="connection-list">
        <div>
          <dt>Source</dt>
          <dd>
            {{
              live
                ? "Miniflux"
                : preview
                  ? "Miniflux API mock"
                  : "Sample reader"
            }}
          </dd>
        </div>
        <div>
          <dt>Mode</dt>
          <dd>{{ modeLabel }}</dd>
        </div>
        <div>
          <dt>Version</dt>
          <dd>{{ identity?.version ?? "Live version unverified" }}</dd>
        </div>
        <div v-if="live">
          <dt>Account</dt>
          <dd>{{ identity?.account ?? "Unverified" }}</dd>
        </div>
        <div v-if="live">
          <dt>Counts</dt>
          <dd>{{ counts?.strategy ?? "Unavailable" }}</dd>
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
        <template v-if="live && editable">
          <div>
            <dt>Last confirmed write</dt>
            <dd>{{ localTime(lastWrite) }}</dd>
          </div>
          <div>
            <dt>Last operation</dt>
            <dd>{{ resultLabel }}</dd>
          </div>
          <div>
            <dt>Activity history</dt>
            <dd>
              {{
                historyOk === undefined
                  ? "Unchecked"
                  : historyOk
                    ? "Available"
                    : "Unavailable"
              }}
            </dd>
          </div>
          <div>
            <dt>Pending operations</dt>
            <dd>{{ pending ? 1 : 0 }}</dd>
          </div>
          <div>
            <dt>Uncertain articles</dt>
            <dd>{{ uncertain.size }}</dd>
          </div>
        </template>
      </dl>
      <button class="primary mt-4" :disabled="blocked" @click="refresh">
        <RefreshCw />Refresh
      </button>
    </dialog>
    <FailedTranslations
      v-if="translated"
      ref="failures"
      :open="showingFailures && !showingMeaningless"
      :api="api"
      @count="failureCount = $event"
      @resolved="resolvedFailure"
    />
    <FailedTranslations
      v-if="translated"
      ref="meaninglessList"
      meaningless
      :prior="failureCount"
      :open="showingFailures && showingMeaningless"
      :api="api"
      @count="meaninglessCount = $event"
      @resolved="failures?.refresh(true)"
    />
    <main v-show="!showingFailures">
      <p v-if="playbackReview" class="meta">
        Offline playback review · Silent 10-second clips · Match sample IDs when
        titles repeat
      </p>
      <div
        class="flex items-center gap-3"
        :class="{ 'live-toolbar': live || playbackReview }"
      >
        <h1 v-if="search" class="min-w-0 truncate" :title="search">
          Search · {{ search }}
        </h1>
        <h1 v-else>
          {{ feed?.title || category?.title || view.name
          }}<sup
            v-if="view.id === 'unread' && !feed && !category && counts?.unread != null"
            class="remaining-unread"
            aria-live="polite"
            aria-atomic="true"
            >{{ counts.unread }}<span class="sr-only"> unread remaining</span></sup
          >
        </h1>
        <div v-if="audio" class="play-menu ml-auto">
          <button
            aria-label="Play All"
            title="Play all matching articles"
            :disabled="blocked || audio.collecting || !entries.length"
            @click="audio.all()"
          >
            <Play /> Play All
          </button>
          <label v-if="mandarin" class="mode-picker">
            <Languages aria-hidden="true" /><ChevronDown aria-hidden="true" />
            <select
              aria-label="Listening mode"
              :title="'Listening mode: ' + audio.modes[audio.listeningMode]"
              v-model="audio.listeningMode"
            >
              <option
                v-for="(label, value) in audio.modes"
                :key="value"
                :value="value"
              >
                {{ label }}
              </option>
            </select>
          </label>
          <button
            :disabled="blocked"
            @click="audio.manager()"
            :title="mandarin ? 'Prepare bilingual articles' : ''"
          >
            Prepare
          </button>
          <button
            aria-label="Play options"
            :aria-expanded="playOptions"
            @click="playOptions = !playOptions"
          >
            <ChevronDown />
          </button>
          <button
            title="Listening queue"
            aria-label="Listening queue"
            @click="audio.drawer()"
          >
            <ListMusic />
          </button>
          <div
            v-if="playOptions"
            class="play-options"
            @click="playOptions = false"
          >
            <button @click="audio.all()">Play all matching</button
            ><button @click="audio.all('loaded')">
              Play loaded ({{ entries.length }})</button
            ><button :disabled="!selected" @click="audio.all('focused')">
              Play from focused article
            </button>
          </div>
        </div>
        <button
          :class="{ 'ml-auto': !audio }"
          aria-label="Refresh"
          title="Refresh"
          :disabled="blocked"
          @click="refresh"
        >
          <RefreshCw />
        </button>
      </div>
      <TranslationPanel
        v-if="translated"
        ref="tr"
        @outcome="failures?.refresh()"
        :listening-mode="mandarin ? audio?.q.mode : undefined"
        @display-selection="
          (mode) => {
            if (mandarin && audio) audio.listeningMode = mode;
          }
        "
        :items="entries"
        :api="api"
        :live="live"
        :selected="selected"
        :playing="audio?.active || undefined"
        :queue="audio?.queueIds() ?? []"
        :feed="feed?.id"
        :category="category?.id"
        :search="search"
        :view="view.id"
      />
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
      <div v-if="lost" class="feedback lost-anchor" role="status">
        Article missing from the refreshed results.
        <button @click="beginning">Return to beginning</button>
      </div>
      <p v-if="freshness" role="status" class="meta">{{ freshness }}</p>
      <p v-if="audioMismatch" role="alert">
        Audio controls require a compatible Reader backend. Restart the Reader
        backend and refresh this page. If this persists, rebuild the frontend
        from the same version.
      </p>
      <div v-if="error" role="alert">
        {{ error }} <button :disabled="blocked" @click="retry()">Retry</button>
      </div>
      <section v-else-if="welcome && !entries.length" class="py-10" role="status">
        <h2 class="text-xl font-semibold">Welcome to News Intelligence Reader</h2>
        <p v-if="welcome === 'waiting'">
          Your feeds are saved. No articles have arrived yet. Refresh this view later to check again.
        </p>
        <p v-else-if="welcome === 'unconfirmed'">
          Your feeds are saved. We couldn't confirm the first refresh. We’ll check for new articles for one minute.
        </p>
        <p v-else>
          Your feeds are ready. We’ve requested your first articles and will check for them for one minute.
        </p>
      </section>
      <p v-else-if="!busy && !entries.length" class="py-10">
        No articles in this view.
      </p>
      <article
        class="queue-extra"
        v-if="
          queueExtra &&
          queueExtra.id === audio?.active &&
          !entries.some((row) => row.id === queueExtra?.id)
        "
        :data-track="queueExtra.id"
        :data-playing="audio.phase"
        :data-language="audio.q.language"
      >
        <small>Playing from queue · outside current results</small>
        <h2>
          <span class="en-head">{{ queueExtra.title }}</span>
        </h2>
        <p>{{ queueExtra.excerpt }}</p>
      </article>
      <article
        v-for="item in entries"
        :key="item.id"
        :class="item.status"
        :data-track="item.id"
        :data-language="
          mandarin && audio?.active === item.id ? audio.q.language : undefined
        "
        :data-playing="audio?.active === item.id ? audio.phase : undefined"
        @focusin="selected = item.id"
        @click="selected = item.id"
      >
        <small v-if="playbackReview" class="meta">Sample #{{ item.id }}</small>
        <ArticleActions
          :audio="audio"
          :item="item"
          :editable="canEdit(item)"
          :blocked="blocked"
          :pending="pending"
          :uncertain="uncertain.has(item.id)"
          @act="perform(item, $event)"
        >
          <button
            v-if="tr"
            class="translation-action"
            :title="tr.label(item.id)"
            :aria-label="tr.label(item.id)"
            :disabled="tr.busy(item.id) || blocked"
            :class="{ 'translated-icon': tr.rows[item.id]?.active }"
            @click="tr.toggle(item.id)"
          >
            <LoaderCircle
              v-if="tr.busy(item.id)"
              class="animate-spin"
            /><Languages v-else />
          </button>
        </ArticleActions>
        <h2>
          <button :aria-disabled="blocked" @click="open(item)">
            <span class="en-head" v-if="tr?.state(item.id) !== 2">{{
              item.title
            }}</span>
            <span lang="zh-Hans" class="zh-head" v-if="tr?.state(item.id)">{{
              tr.rows[item.id]?.active?.title || tr.missing(item.id)
            }}</span>
          </button>
        </h2>
        <p class="en-text" v-if="tr?.state(item.id) !== 2">
          {{ item.excerpt || "No feed text available." }}
        </p>
        <p
          class="zh-text"
          lang="zh-Hans"
          v-if="tr?.state(item.id) && tr.rows[item.id]?.active?.excerpt"
        >
          {{ tr.rows[item.id].active?.excerpt }}
        </p>
        <small
          v-if="
            tr?.errors[item.id] &&
            (!tr.state(item.id) || tr.rows[item.id]?.active)
          "
          role="alert"
          >{{ tr.errors[item.id] }}</small
        >
        <small
          v-if="prepared?.id === item.id"
          class="prep-hint"
          title="Current recordings and translation · ✓ ready · – missing"
        >
          English {{ prepared.en ? "✓" : "–" }} · Translation
          {{ prepared.text ? "✓" : "–" }} · Mandarin
          {{ prepared.zh ? "✓" : "–" }}
        </small>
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
      class="reading"
      @cancel="blocked && $event.preventDefault()"
      @close="closeDetail"
    >
      <div class="reading-bar flex items-center">
        <button
          aria-label="Previous article"
          title="Previous article (P)"
          :disabled="blocked || !adjacent(-1)"
          @click="navigate(-1)"
        >
          ‹
        </button>
        <button
          aria-label="Next article"
          title="Next article (N)"
          :disabled="blocked || !adjacent(1)"
          @click="navigate(1)"
        >
          ›
        </button>
        <span class="meta" role="status" v-if="busy">Loading…</span>
        <button
          class="ml-auto"
          aria-label="Close article"
          autofocus
          :disabled="blocked"
          @click="dialog?.close()"
        >
          <X />
        </button>
      </div>
      <p role="alert" v-if="error && detail">
        {{ error }} <button :disabled="blocked" @click="retry()">Retry</button>
      </p>
      <template v-if="detail">
        <small>RSS FEED CONTENT</small>
        <small v-if="playbackReview" class="meta"
          >Sample #{{ detail.id }}</small
        >
        <ArticleActions
          :audio="audio"
          :item="detail"
          :editable="canEdit(detail)"
          :blocked="blocked"
          :pending="pending"
          :uncertain="uncertain.has(detail.id)"
          @act="perform(detail, $event)"
        >
          <button
            v-if="tr"
            class="translation-action"
            :title="tr.label(detail.id)"
            :aria-label="tr.label(detail.id)"
            :disabled="tr.busy(detail.id) || blocked"
            :class="{ 'translated-icon': tr.rows[detail.id]?.active }"
            @click="tr.toggle(detail.id)"
          >
            <LoaderCircle
              v-if="tr.busy(detail.id)"
              class="animate-spin"
            /><Languages v-else />
          </button>
        </ArticleActions>
        <p role="status" v-if="slow || notice">
          {{ slow ? "Synchronizing…" : notice }}
        </p>
        <h2 id="article-title">
          <span v-if="tr?.state(detail.id) !== 2">{{ detail.title }}</span>
          <span lang="zh-Hans" class="zh-head" v-if="tr?.state(detail.id)">{{
            tr.rows[detail.id]?.active?.title || tr.missing(detail.id)
          }}</span>
        </h2>
        <template v-if="tr">
          <p v-if="tr.state(detail.id) === 1">{{ detail.excerpt }}</p>
          <p v-if="tr.state(detail.id)" class="zh-text" lang="zh-Hans">
            {{ tr.rows[detail.id]?.active?.excerpt }}
          </p>
          <button @click="tr.open(detail.id)">Translation history</button>
          <small v-if="tr.rows[detail.id]?.active" class="meta"
            >{{ tr.rows[detail.id].active?.model }} · #{{
              tr.rows[detail.id].active?.id
            }}
            ·
            {{ new Date(tr.rows[detail.id].active!.created).toLocaleString() }}
            · {{ tr.rows[detail.id].active?.ms }} ms</small
          >
          <p role="alert" v-if="tr.errors[detail.id]">
            {{ tr.errors[detail.id] }}
          </p>
        </template>
        <dl
          class="article-dates meta"
          aria-label="Article dates in Sydney time"
          aria-live="polite"
        >
          <div>
            <dt>Published</dt>
            <dd>{{ localTime(detail.publishedAt) }}</dd>
          </div>
          <div v-if="live">
            <dt>Retrieved</dt>
            <dd>{{ localTime(detail.createdAt) }}</dd>
          </div>
          <div v-if="!live || detail.status === 'read' || detail.activity.read">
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
        <details v-if="tr?.state(detail.id)" :open="tr.state(detail.id) === 1">
          <summary>Original feed content · untranslated</summary>
          <p class="prose">{{ detail.contentText }}</p>
        </details>
        <section v-else-if="detail.blocks?.length" class="prose">
          <template v-for="(block, i) in detail.blocks" :key="i">
            <h3 v-if="block.kind === 'heading'">{{ block.text }}</h3>
            <blockquote v-else-if="block.kind === 'quote'">
              {{ block.text }}
            </blockquote>
            <p v-else :class="block.kind">{{ block.text }}</p>
          </template>
        </section>
        <p v-else class="my-6">
          {{ detail.contentText || "No feed text available." }}
        </p>
      </template>
    </dialog>
  </div>
</template>
