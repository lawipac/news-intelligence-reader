import { nextTick, computed, onUnmounted, reactive, ref, watch } from "vue";
import { useListeningQueue, unique, type Track } from "./useListeningQueue";
import { useNarration, type Inputs, type Job } from "./useNarration";
export function clock(seconds: number) {
  const n = Math.max(0, Math.floor(seconds || 0));
  return Math.floor(n / 60) + ":" + String(n % 60).padStart(2, "0");
}
export function useAudioPlayer(p: Inputs) {
  const q = reactive(useListeningQueue(p)),
    n = reactive(useNarration(p));
  const player = ref<HTMLAudioElement>(),
    active = ref<number>(),
    duration = ref(0);
  const phase = ref<
    | "idle"
    | "preparing"
    | "playing"
    | "paused"
    | "between"
    | "blocked"
    | "stopped"
  >("idle");
  const paused = computed(
    () => !["playing", "between", "preparing"].includes(phase.value),
  );
  const speed = ref(Number(localStorage.getItem("reader.rate")) || 1),
    volume = ref(Number(localStorage.getItem("reader.volume") ?? 1));
  const follow = ref(localStorage.getItem("reader.follow") || "smart"),
    suspended = ref(false);
  const collecting = ref(false),
    proposal = ref<Track[]>(),
    preparing = ref<number>();
  const channel =
    typeof BroadcastChannel !== "undefined"
      ? new BroadcastChannel("reader-playback")
      : null;
  let version = 0,
    collection = 0,
    timer = 0,
    lease = 0,
    failures = 0,
    tick = 0,
    lastSave = 0,
    clip = "",
    closed = false;
  let ahead: { id: number; job: Job } | undefined;
  function playback() {
    const a = player.value;
    if (!a) return;
    a.volume = volume.value;
    a.defaultPlaybackRate = speed.value;
    a.playbackRate = speed.value;
    localStorage.setItem("reader.rate", String(speed.value));
    localStorage.setItem("reader.volume", String(volume.value));
  }
  let queueView = "";
  function viewKey() {
    return p.view + "-" + (p.category ?? 0);
  }
  function keepVisible() {
    const row = document.querySelector<HTMLElement>(
      'article[data-track="' + q.current + '"]',
    );
    if (!row) return false;
    const bar = document.querySelector(".listen-bar")?.getBoundingClientRect();
    const toolbar = document
      .querySelector(".live-toolbar")
      ?.getBoundingClientRect();
    const top = (toolbar?.height ?? 0) + 12;
    const bottom =
      Math.min(window.innerHeight, bar?.top ?? window.innerHeight) - 12;
    const rect = row.getBoundingClientRect();
    // Keep the headline visible when a whole article cannot fit.
    if (rect.top < top || rect.bottom > bottom) {
      const delta =
        rect.top < top || rect.height > bottom - top
          ? rect.top - top
          : rect.bottom - bottom;
      if (Math.abs(delta) > 0.5)
        window.scrollBy({ top: delta, behavior: "instant" });
    }
    return true;
  }
  const follows = () =>
    follow.value === "always" || (follow.value === "smart" && !suspended.value);
  function resize() {
    const height =
      document.querySelector(".listen-bar")?.getBoundingClientRect().height ??
      0;
    document.body.style.setProperty(
      "--player-clearance",
      Math.ceil(height + 26) + "px",
    );
    if (active.value && follows()) keepVisible();
  }
  const observer = new ResizeObserver(resize);
  watch(
    () => !!(q.rows.length || n.notice || q.warning || collecting.value),
    () => {
      observer.disconnect();
      const bar = document.querySelector(".listen-bar");
      if (bar) observer.observe(bar);
      const toolbar = document.querySelector(".live-toolbar");
      if (toolbar) observer.observe(toolbar);
    },
    { flush: "post" },
  );
  window.addEventListener("resize", resize);
  async function locate(manual = true) {
    if (manual) suspended.value = false;
    const token = version;
    await nextTick();
    if (token !== version) return;
    if (
      q.current &&
      (manual || queueView === viewKey()) &&
      !p.items.some((i) => i.id === q.current)
    ) {
      await p.reveal(q.current);
      await nextTick();
    }
    if (token !== version || (!manual && !follows())) return;
    if (!keepVisible() && manual) {
      q.drawer = true;
      q.warning = "Playing article is outside the visible list.";
    }
    if (q.drawer) {
      await nextTick();
      document
        .querySelector(".listen-drawer .now")
        ?.scrollIntoView({ block: "nearest" });
    }
  }
  function suspend() {
    if (follow.value === "smart" && active.value) suspended.value = true;
  }
  watch(follow, (v) => {
    localStorage.setItem("reader.follow", v);
    suspended.value = false;
    if (active.value && v !== "off") void locate(false);
  });
  window.addEventListener("wheel", suspend, { passive: true });
  window.addEventListener("touchmove", suspend, { passive: true });
  function account() {
    if (tick) {
      q.listened += (performance.now() - tick) / 1000;
      tick = 0;
    }
  }
  function release() {
    version++;
    account();
    clearTimeout(timer);
    clearInterval(lease);
    const a = player.value;
    if (a) {
      a.onplaying =
        a.onpause =
        a.onended =
        a.onerror =
        a.ontimeupdate =
        a.onloadedmetadata =
          null;
      a.pause();
      a.removeAttribute("src");
      a.load();
    }
    active.value = undefined;
    duration.value = 0;
    clip = "";
    ahead = undefined;
    preparing.value = undefined;
  }
  function stop() {
    if (player.value && clip && !player.value.ended)
      q.position = player.value.currentTime;
    if (phase.value === "between" && q.rows[q.index + 1]) {
      q.current = q.rows[q.index + 1].id;
      q.position = 0;
    }
    collection++;
    collecting.value = false;
    proposal.value = undefined;
    release();
    phase.value = "stopped";
    q.recover = false;
    n.notice = "";
    n.previous = undefined;
    q.persist();
  }
  function clear() {
    stop();
    q.rows = [];
    q.current = undefined;
    q.complete = false;
    q.position = 0;
    q.listened = 0;
    q.drawer = false;
    q.warning = "";
    q.persist();
  }
  function finish() {
    release();
    phase.value = "idle";
    q.complete = true;
    q.position = 0;
    n.notice = "Listening completed";
    q.persist();
  }
  function nextAfterEnd() {
    const next = q.rows[q.index + 1];
    if (!next) {
      finish();
      return;
    }
    const token = version;
    phase.value = "between";
    q.persist(next.id);
    timer = window.setTimeout(() => {
      if (token !== version) return;
      const successor = q.rows[q.index + 1];
      if (successor) void start(successor.id);
      else finish();
    }, q.gap);
  }
  function failed(e: unknown) {
    const msg = (e as Error).message;
    const individual =
      (e as { individual?: boolean }).individual ||
      /Article unavailable|No English text|headline only/i.test(msg);
    if (q.track) q.track.state = "failed";
    release();
    n.notice = msg;
    phase.value = "blocked";
    q.warning = "Article " + (q.index + 1) + " failed · " + msg;
    if (individual && ++failures < 3) nextAfterEnd();
    else q.persist();
  }
  async function prepare() {
    const row = q.rows[q.index + 1];
    if (
      !row ||
      phase.value !== "playing" ||
      preparing.value ||
      ahead?.id === row.id
    )
      return;
    const token = version;
    preparing.value = row.id;
    try {
      await q.resolve(row);
      if (
        token !== version ||
        phase.value !== "playing" ||
        q.rows[q.index + 1]?.id !== row.id
      )
        return;
      const job = await n.generate(row.id, "prepare");
      if (token === version && q.rows[q.index + 1]?.id === row.id)
        ahead = { id: row.id, job };
    } catch {
      if (token === version)
        q.warning = "Preparation deferred. Will check again at playback.";
    } finally {
      if (token === version) preparing.value = undefined;
    }
  }
  async function playMedia(a: HTMLAudioElement, token: number) {
    try {
      await a.play();
    } catch {
      if (token === version && a.paused) {
        phase.value = "paused";
        n.notice = "Playback paused. Press Play to resume.";
      }
    }
  }
  async function start(
    id: number,
    offset = 0,
    previous?: string,
    repair = false,
  ) {
    const row = q.rows.find((r) => r.id === id);
    if (!row || closed) return;
    const prepared = ahead?.id === id ? ahead.job : undefined;
    release();
    const token = version;
    q.complete = false;
    if (q.recover && !queueView) queueView = viewKey();
    q.recover = false;
    q.current = id;
    q.position = offset;
    row.state = "waiting";
    suspended.value = false;
    active.value = id;
    phase.value = "preparing";
    n.notice = "Preparing narration…";
    n.previous = undefined;
    q.persist();
    try {
      await q.resolve(row);
      if (token !== version) return;
      const job = previous
        ? { clip: previous, offline: false, fallback: false }
        : repair
          ? await n.generate(id, "regenerate")
          : prepared || (await n.generate(id));
      if (token !== version) return;
      const a = player.value;
      if (!a) return;
      n.notice = job.offline
        ? "Cached audio · freshness unknown."
        : job.fallback
          ? "Headline only."
          : "";
      clip = job.clip;
      a.onloadedmetadata = () => {
        if (token !== version) return;
        duration.value = a.duration;
        if (offset > 0 && offset < a.duration) a.currentTime = offset;
        else if (offset) q.position = 0;
      };
      a.onwaiting = () => {
        if (token === version) account();
      };
      a.onplaying = () => {
        if (token !== version) return;
        phase.value = "playing";
        if (n.notice.startsWith("Playback paused")) n.notice = "";
        channel?.postMessage("playing");
        tick ||= performance.now();
        if (follows()) void locate(false);
        void prepare();
      };
      a.ontimeupdate = () => {
        if (token !== version) return;
        q.position = a.currentTime;
        if (phase.value === "playing" && !a.paused) {
          account();
          tick = performance.now();
          if (Date.now() - lastSave >= 5000) {
            lastSave = Date.now();
            q.persist();
          }
        }
      };
      a.onpause = () => {
        if (token !== version || a.ended) return;
        account();
        q.position = a.currentTime;
        phase.value = "paused";
        q.persist();
      };
      a.onended = () => {
        if (token !== version || !a.ended) return;
        account();
        row.state = "played";
        q.position = 0;
        failures = 0;
        nextAfterEnd();
      };
      a.onerror = () => {
        if (token !== version || !a.error) return;
        if (!repair && a.error.code === 3) {
          void start(id, 0, undefined, true);
          return;
        }
        failed(
          Object.assign(Error("Audio stream failed. Retry or skip."), {
            individual: a.error.code === 3,
          }),
        );
      };
      a.src = "/api/audio/" + clip;
      playback();
      lease = window.setInterval(() => {
        void p.api("audio/" + clip + "/keep", {}).catch(() => {
          if (token === version) q.warning = "Unable to renew audio lease.";
        });
      }, 45000);
      await playMedia(a, token);
    } catch (e) {
      if (token === version) failed(e);
    }
  }
  function toggle() {
    const a = player.value;
    if (phase.value === "between" || phase.value === "preparing") {
      clearTimeout(timer);
      if (phase.value === "between" && q.rows[q.index + 1]) {
        q.current = q.rows[q.index + 1].id;
        q.position = 0;
      }
      release();
      phase.value = "paused";
      active.value = q.current;
      n.notice = "Paused";
      q.persist();
      return true;
    }
    if (!a || !clip) {
      if (q.current) void start(q.current, q.position);
      return !!q.current;
    }
    if (a.paused) void playMedia(a, version);
    else a.pause();
    return true;
  }
  if (channel)
    channel.onmessage = () => {
      if (["playing", "preparing", "between"].includes(phase.value)) toggle();
    };
  function seek(at: number) {
    const a = player.value;
    if (a && clip && duration.value) {
      a.currentTime = Math.max(0, Math.min(duration.value, at));
      q.position = a.currentTime;
      q.persist();
    }
  }
  function jump(id: number) {
    if (id !== q.current && q.track?.state === "waiting")
      q.track.state = "skipped";
    void start(id);
  }
  function step(direction: number) {
    const row = q.rows[q.index + direction];
    if (row) jump(row.id);
    else if (direction > 0 && q.track) {
      if (q.track.state === "waiting") q.track.state = "skipped";
      finish();
    }
  }
  function add(id: number, next = false) {
    if (q.current === id) return;
    const old = q.rows.find((r) => r.id === id);
    if (old && !next) return;
    if (!old && q.rows.length >= q.limit) {
      q.warning = "Queue limit reached.";
      return;
    }
    const row: Track = old || {
      id,
      title: p.items.find((i) => i.id === id)?.title,
      state: "waiting",
    };
    if (old) q.rows = q.rows.filter((r) => r.id !== id);
    row.state = "waiting";
    q.rows.splice(next ? q.index + 1 : q.rows.length, 0, row);
    if (!q.current) q.current = id;
    q.complete = false;
    q.persist();
    void prepare();
  }
  function remove(id: number) {
    if (id === q.current) return;
    q.rows = q.rows.filter((r) => r.id !== id);
    q.persist();
    void prepare();
  }
  async function run(id: number, force = false) {
    if (force) {
      if (n.status[id] === "generating") return;
      n.notice = "Regenerating…";
      n.previous = undefined;
      if (ahead?.id === id) ahead = undefined;
      try {
        await n.generate(id, "regenerate");
        n.notice = "Narration regenerated.";
      } catch (e) {
        n.notice = (e as Error).message;
      }
      return;
    }
    if (
      active.value === id &&
      phase.value !== "between" &&
      n.status[id] !== "outdated"
    ) {
      toggle();
      return;
    }
    if (!q.rows.some((r) => r.id === id)) {
      if (q.complete) {
        q.rows = [];
        q.current = undefined;
        q.listened = 0;
      }
      add(id, true);
    }
    if (q.rows.some((r) => r.id === id)) jump(id);
  }
  async function all(mode = "all") {
    if (collecting.value) return;
    const op = ++collection;
    collecting.value = true;
    try {
      const key = viewKey();
      const list = await q.collect(mode);
      if (op !== collection) return;
      if (q.rows.length && !q.complete) proposal.value = list;
      else {
        queueView = key;
        replace(list);
      }
    } catch (e) {
      if (op === collection) q.warning = (e as Error).message;
    } finally {
      if (op === collection) collecting.value = false;
    }
  }
  function replace(list: Track[]) {
    proposal.value = undefined;
    q.rows = list;
    q.drawer = false;
    q.listened = 0;
    failures = 0;
    suspended.value = false;
    if (list[0]) void start(list[0].id);
  }
  function append() {
    const list = proposal.value || [];
    const merged = unique(
      [...q.rows, ...list],
      Math.max(q.limit, q.rows.length),
    );
    if (merged.length < new Set([...q.rows, ...list].map((r) => r.id)).size)
      q.warning = "Queue limit reached.";
    q.rows = merged;
    proposal.value = undefined;
    q.persist();
    void prepare();
  }
  function retry() {
    replace(
      q.rows
        .filter((r) => r.state === "failed")
        .map((r) => ({ ...r, state: "waiting" })),
    );
  }
  function replay() {
    replace(q.rows.map((r) => ({ ...r, state: "waiting" })));
  }
  function changed() {
    ahead = undefined;
    void n.refresh();
  }
  function pageSave() {
    if (active.value && phase.value !== "between") q.persist();
  }
  window.addEventListener("pagehide", pageSave);
  onUnmounted(() => {
    closed = true;
    collection++;
    release();
    observer.disconnect();
    window.removeEventListener("resize", resize);
    document.body.style.removeProperty("--player-clearance");
    channel?.close();
    window.removeEventListener("pagehide", pageSave);
    window.removeEventListener("wheel", suspend);
    window.removeEventListener("touchmove", suspend);
  });
  return {
    q,
    n,
    active,
    paused,
    player,
    duration,
    phase,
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
  };
}
