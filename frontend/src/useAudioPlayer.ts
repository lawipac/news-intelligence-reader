import { prefs, scopeName, profile, accountApi } from "./account";
import { nextTick, computed, onUnmounted, reactive, ref, watch } from "vue";
import {
  useListeningQueue,
  unique,
  tracks,
  following,
  type Mode,
  type Language,
  type Track,
} from "./useListeningQueue";
import { useNarration, type Inputs } from "./useNarration";
// Only contiguous played ranges count. Allow for media timer rounding.
export function playedThrough(ranges: TimeRanges, prefix = 0) {
  for (let i = 0; i < ranges.length; i++) {
    if (ranges.start(i) > prefix + 0.05) break;
    prefix = Math.max(prefix, ranges.end(i));
  }
  return prefix;
}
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
  const speed = ref(Number(prefs.getItem("reader.rate")) || 1),
    volume = ref(Number(prefs.getItem("reader.volume") ?? 1));
  const zhSpeed = ref(Number(prefs.getItem("reader.zhRate")) || 1);
  const rate = computed({
    get: () => (q.language === "zh" ? zhSpeed.value : speed.value),
    set: (v: number) => {
      if (q.language === "zh") zhSpeed.value = v;
      else speed.value = v;
    },
  });
  const gap = ref(Number(prefs.getItem("reader.languageGap") ?? 800)),
    strict = ref(prefs.getItem("reader.strict") === "true");
  const order = computed(() => tracks(q.override ?? q.mode));
  let transition: Language | undefined;
  const missed = { en: 0, zh: 0 };
  const failedIds = new Set<number>();
  const follow = ref(prefs.getItem("reader.follow") || "smart"),
    suspended = ref(false);
  const collecting = ref(false),
    proposal = ref<Track[]>(),
    preparing = ref<number>();
  const channel =
    typeof BroadcastChannel !== "undefined"
      ? new BroadcastChannel(scopeName("reader-playback"))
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
  let gapDue = 0,
    remainingGap = 0;
  const ahead = new Map<number, Partial<Record<Language, string>>>();

  const shown = computed(
    () => !!(q.rows.length || n.notice || q.warning || collecting.value),
  );
  // Explicit changes only. Restoring a saved session must retain its recording and cursor.
  const listeningMode = computed({
    get: () => q.mode,
    set: (mode: Mode) => {
      if (p.mandarin && mode !== q.mode) void changeLanguage(mode);
    },
  });
  async function changeLanguage(mode: Mode) {
    const resume = !paused.value;
    const wasPaused = phase.value === "paused";
    const id = q.current;
    const op = ++collection;
    collecting.value = false;
    proposal.value = undefined;
    const same =
      !!clip &&
      q.language === tracks(mode)[0] &&
      !q.complete &&
      phase.value !== "between";
    q.mode = mode;
    ahead.clear();
    n.withdraw();
    failedIds.clear();
    failures = missed.en = missed.zh = 0;
    n.previous = undefined;
    q.warning = "";
    if (!same) {
      release();
      remainingGap = 0;
      resetLanguage();
      q.position = 0;
      phase.value = wasPaused ? "paused" : "stopped";
      n.notice = wasPaused ? "Paused" : "";
    } else {
      q.done = [];
      q.override = undefined;
    }
    q.complete = false;
    q.recover = false;
    if (!q.rows.length) {
      const key = viewKey();
      collecting.value = true;
      try {
        const { list, more } = await q.snapshot("all");
        if (op !== collection || closed || q.rows.length) return;
        if (key !== viewKey()) {
          q.warning = "View changed. Choose Play All to load this view.";
          return;
        }
        flow = continuous(list, more);
        q.rows = list;
        queueView = key;
        q.listened = 0;
      } catch (e) {
        if (op === collection) q.warning = (e as Error).message;
        return;
      } finally {
        if (op === collection) collecting.value = false;
      }
    }
    const index = Math.max(
      0,
      q.rows.findIndex((r) => r.id === id),
    );
    q.rows = q.rows.map((row, i) =>
      i < index ? row : { ...row, state: "waiting" as const },
    );
    q.current = q.rows[index]?.id;
    if (!same && q.current) {
      if (resume) void start(q.current);
      else if (wasPaused) active.value = q.current;
    }
    q.persist();
  }
  watch(
    () => q.mode,
    (mode) => {
      if (!p.mandarin) return;
      prefs.setItem("reader.mode", mode);
      ahead.clear();
      if (q.rows.length) q.persist();
      if (phase.value === "playing") void prepare();
    },
  );
  watch([gap, strict, zhSpeed], () => {
    prefs.setItem("reader.languageGap", String(gap.value));
    prefs.setItem("reader.strict", String(strict.value));
    prefs.setItem("reader.zhRate", String(zhSpeed.value));
  });
  function playback() {
    const a = player.value;
    if (!a) return;
    a.volume = volume.value;
    a.defaultPlaybackRate = rate.value;
    a.playbackRate = rate.value;
    a.preservesPitch = true;
    prefs.setItem("reader.rate", String(speed.value));
    prefs.setItem("reader.volume", String(volume.value));
  }
  // Play All uses a bounded active batch. Keep only IDs across batch boundaries.
  function continuous(list: Track[], more: boolean) {
    return {
      seen: new Set(list.map((row) => row.id)),
      played: new Set<number>(),
      more,
    };
  }
  let flow: ReturnType<typeof continuous> | undefined;
  let proposedFlow: typeof flow;
  let queueView = "";
  function viewKey() {
    return p.search
      ? "search:" + p.search
      : p.view + "-" + (p.category ?? 0) + (p.feed ? "-" + p.feed : "");
  }
  // Replay remains available until the user leaves this article list.
  watch(viewKey, () => {
    if (q.complete) clear();
  });
  function keepVisible(position = false) {
    const row = document.querySelector<HTMLElement>(
      'article[data-track="' + q.current + '"]',
    );
    if (!row) return false;
    const bar = document.querySelector(".listen-bar")?.getBoundingClientRect();
    const toolbar = document
      .querySelector(".live-toolbar")
      ?.getBoundingClientRect();
    const top = Math.max(0, toolbar?.bottom ?? 0) + 12;
    const bottom =
      Math.min(window.innerHeight, bar?.top ?? window.innerHeight) - 12;
    const section = row.querySelector(
      q.language === "zh" ? ".zh-head" : ".en-head",
    );
    const bounds = row.getBoundingClientRect();
    const portion = section?.getBoundingClientRect();
    const rect =
      portion && portion.height && bounds.height > bottom - top
        ? portion
        : bounds;
    // Keep the headline visible when a whole article cannot fit.
    if (position || rect.top < top || rect.bottom > bottom) {
      const delta = position
        ? rect.top - top - Math.max(0, bottom - top - rect.height) / 3
        : rect.top < top || rect.height > bottom - top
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
    if (active.value && follows() && inQueueView()) keepVisible();
  }
  const observer = new ResizeObserver(resize);
  watch(
    shown,
    () => {
      observer.disconnect();
      const bar = document.querySelector(".listen-bar");
      if (bar) observer.observe(bar);
      const toolbar = document.querySelector(".live-toolbar");
      if (toolbar) observer.observe(toolbar);
      // A translation above the active row can move it without resizing the toolbar.
      if (bar) observer.observe(document.body);
    },
    { flush: "post" },
  );
  window.addEventListener("resize", resize);
  let positioned: number | undefined;
  function inQueueView() {
    return !queueView || queueView === viewKey();
  }
  async function locate(manual = true) {
    if (manual) suspended.value = false;
    const token = version;
    await nextTick();
    if (token !== version || (!manual && (!follows() || !inQueueView())))
      return;
    if (
      q.current &&
      !p.items.some((i) => i.id === q.current) &&
      !document.querySelector('.queue-extra[data-track="' + q.current + '"]')
    ) {
      await p.reveal(
        q.current,
        () => token === version && (manual || (follows() && inQueueView())),
      );
      await nextTick();
    }
    if (token !== version || (!manual && (!follows() || !inQueueView())))
      return;
    const found = keepVisible(manual || positioned !== q.current);
    if (found) {
      positioned = q.current;
      if (q.warning === "Playing article is outside the visible list.")
        q.warning = "";
      if (inQueueView() && follows()) {
        const missing = q.rows
          .slice(q.index + 1, q.index + 6)
          .find((row) => !p.items.some((item) => item.id === row.id));
        if (missing)
          void p.reveal(
            missing.id,
            () => token === version && follows() && inQueueView(),
            true,
          );
      }
    } else {
      if (manual) q.drawer = true;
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
    prefs.setItem("reader.follow", v);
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
  let heartbeat = 0;
  function relinquish() {
    if (!heartbeat) return;
    clearInterval(heartbeat);
    heartbeat = 0;
    void accountApi("listening/lease/release", {}).catch(() => {});
  }
  function release(nextId?: number) {
    relinquish();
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
    if (!nextId || preparing.value !== nextId) n.withdraw();
    preparing.value = undefined;
  }
  function halt() {
    if (player.value && clip && !player.value.ended)
      q.position = player.value.currentTime;
    if (phase.value === "between" && !transition && q.rows[q.index + 1]) {
      resetLanguage();
      q.current = q.rows[q.index + 1].id;
      q.position = 0;
    }
    pausedRefill = false;
    remainingGap = 0;
    collection++;
    collecting.value = false;
    proposal.value = undefined;
    release();
    phase.value = "stopped";
    q.recover = false;
    n.notice = "";
    n.previous = undefined;
  }
  function stop() {
    halt();
    q.persist();
  }
  function clear() {
    halt();
    flow = undefined;
    queueView = "";
    positioned = undefined;
    resetLanguage();
    failedIds.clear();
    missed.en = missed.zh = 0;
    failures = 0;
    ahead.clear();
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
    flow = undefined;
    release();
    phase.value = "idle";
    q.complete = true;
    q.position = 0;
    n.notice = "Listening completed";
    q.persist();
  }
  function resetLanguage(mode?: Mode) {
    transition = undefined;
    q.covered = 0;
    q.heard = [];
    q.override = mode;
    q.done = [];
    q.recording = "";
    q.language = tracks(mode ?? q.mode)[0];
  }
  function afterLanguage() {
    if (!q.done.includes(q.language)) q.done.push(q.language);
    const other = following(q.override ?? q.mode, q.language, q.done);
    if (!other) return false;
    transition = other;
    q.covered = 0;
    q.language = other;
    q.recording = "";
    q.position = 0;
    phase.value = "between";
    q.persist();
    waitForLanguage(gap.value);

    return true;
  }
  function waitForLanguage(delay: number) {
    const token = version;
    gapDue = performance.now() + delay;
    timer = window.setTimeout(() => {
      if (token === version && q.current)
        void start(q.current, 0, undefined, true);
    }, delay);
  }
  function languageStep(direction: number) {
    const index = order.value.indexOf(q.language);
    const lang = order.value[index + direction];
    if (!lang || !q.current) return;
    q.done = order.value.slice(0, index + direction);
    q.covered = 0;
    q.language = lang;
    void start(q.current, 0, undefined, true);
  }
  function nextAfterEnd() {
    transition = undefined;
    const next = q.rows[q.index + 1];
    if (!next && !(flow?.more && inQueueView())) {
      finish();
      return;
    }
    const token = version;
    phase.value = "between";
    gapDue = performance.now() + q.gap;
    q.persist(next?.id);
    timer = window.setTimeout(() => {
      if (token !== version) return;
      void advance(token);
    }, q.gap);
  }
  async function advance(token: number) {
    const batch = flow;
    const refill = !q.rows[q.index + 1] && batch?.more;
    if (batch && inQueueView() && (refill || batch.played.size >= 30)) {
      const valid = () =>
        !closed && version === token && batch === flow && inQueueView();
      try {
        const items = await p.turnPage(
          batch.played,
          batch.seen,
          !!refill,
          valid,
        );
        if (token !== version || closed) return;
        if (valid()) {
          batch.played.clear();
          if (refill && items.length && !q.rows[q.index + 1]) {
            const list = items.slice(0, q.limit).map(({ id, title }) => ({
              id,
              title,
              state: "waiting" as const,
            }));
            if (q.reverse) list.reverse();
            for (const item of list) batch.seen.add(item.id);
            q.rows = list;
            ahead.clear();
            failedIds.clear();
            q.warning = "";
            void start(list[0].id);
            return;
          }
        }
      } catch (e) {
        if (valid()) {
          finish();
          q.warning = (e as Error).message;
        }
        return;
      }
    }
    const successor = q.rows[q.index + 1];
    if (successor) void start(successor.id);
    else finish();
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
    if (order.value.length > 1) {
      if (q.current) failedIds.add(q.current);
      q.warning =
        "Article " +
        (q.index + 1) +
        " · " +
        q.language.toUpperCase() +
        " failed · " +
        msg;
      if (strict.value || ++missed[q.language] >= 3) {
        q.persist();
        return;
      }
      if (!afterLanguage()) nextAfterEnd();
    } else if (individual && ++failures < 3) nextAfterEnd();
    else q.persist();
  }
  async function prepare() {
    if (phase.value !== "playing" || preparing.value) return;
    const token = version;
    const other = following(q.override ?? q.mode, q.language, q.done);
    if (other && q.current) {
      preparing.value = q.current;
      try {
        await n.narrate(q.current, other, "second");
      } catch {
        if (token === version)
          q.warning = "Second language pending. Will retry at playback.";
      } finally {
        if (token === version) preparing.value = undefined;
      }
      if (token !== version) return;
    }
    const upcoming = () => q.rows.slice(q.index + 1, q.index + 1 + q.lookahead);
    for (const id of ahead.keys())
      if (!upcoming().some((r) => r.id === id)) ahead.delete(id);
    const seen = new Set<number>();
    while (token === version && phase.value === "playing") {
      const row = upcoming().find(
        (r) =>
          !seen.has(r.id) &&
          tracks(q.mode).some((lang) => !ahead.get(r.id)?.[lang]),
      );
      if (!row) break;
      seen.add(row.id);
      preparing.value = row.id;
      try {
        await q.resolve(row);
        if (
          token !== version ||
          phase.value !== "playing" ||
          !upcoming().includes(row)
        )
          continue;
        for (const lang of tracks(q.mode)) {
          if (
            token !== version ||
            phase.value !== "playing" ||
            !upcoming().includes(row)
          )
            break;
          if (ahead.get(row.id)?.[lang]) continue;
          const job = await n.narrate(row.id, lang, "prepare");
          if (token === version && tracks(q.mode).includes(lang))
            ahead.set(row.id, { ...ahead.get(row.id), [lang]: job.clip });
        }
      } catch {
        if (token === version && phase.value === "playing")
          q.warning = "Preparation deferred. Will check again at playback.";
        break;
      } finally {
        if (token === version) preparing.value = undefined;
      }
    }
  }
  async function playMedia(a: HTMLAudioElement, token: number) {
    try {
      if (profile.value) {
        await accountApi("listening/lease/start", {});
        if (token !== version) return;
        clearInterval(heartbeat);
        heartbeat = window.setInterval(async () => {
          try {
            const r = await accountApi<{ active: boolean }>(
              "listening/lease/keep",
              {},
            );
            if (r.active) return;
          } catch {
            /* Fail closed on a lost playback lease. */
          }
          if (token === version) {
            a.pause();
            n.notice =
              "Playback paused. Check the active device or connection.";
          }
        }, 4000);
      }
      await a.play();
    } catch {
      if (token === version && a.paused) {
        relinquish();
        phase.value = "paused";
        n.notice = "Playback paused. Press Play to resume.";
      }
    }
  }
  async function start(
    id: number,
    offset = 0,
    previous?: string,
    resuming = false,
    temporary?: Mode,
  ) {
    const row = q.rows.find((r) => r.id === id);
    if (!row || closed) return;
    transition = undefined;
    pausedRefill = false;
    remainingGap = 0;
    if (!resuming) {
      resetLanguage(temporary);
      failedIds.delete(id);
      suspended.value = false;
    }
    if (phase.value === "blocked" && q.current === id) failedIds.delete(id);
    const prior = q.recording;
    ahead.delete(id);
    release(id);
    const token = version;
    q.complete = false;
    if (q.recover && !queueView) queueView = viewKey();
    q.recover = false;
    q.current = id;
    q.position = offset;
    row.state = "waiting";
    active.value = id;
    phase.value = "preparing";
    n.notice =
      q.language === "zh"
        ? "Preparing translation and Mandarin audio…"
        : "Preparing narration…";
    n.previous = undefined;
    q.persist();
    try {
      await q.resolve(row);
      if (token !== version) return;
      const job = previous
        ? { clip: previous, offline: false, fallback: false }
        : await n.narrate(id, q.language);
      if (token !== version) return;
      const a = player.value;
      if (!a) return;
      n.notice = job.offline
        ? "Cached audio · freshness unknown."
        : job.fallback
          ? "Headline only."
          : "";
      if (prior !== job.clip) q.covered = 0;
      if (prior && prior !== job.clip) {
        offset = 0;
        q.position = 0;
      }
      clip = q.recording = job.clip;
      q.persist();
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
        q.covered = playedThrough(a.played, q.covered);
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
        q.covered = playedThrough(a.played, q.covered);
        relinquish();
        account();
        q.position = a.currentTime;
        phase.value = "paused";
        n.withdraw();
        q.persist();
      };
      let ended = false;
      a.onended = () => {
        if (token !== version || !a.ended || ended) return;
        ended = true;
        q.covered = playedThrough(a.played, q.covered);
        if (
          q.covered > 0 &&
          q.covered + 0.05 >= a.duration &&
          !q.heard.includes(q.language)
        )
          q.heard.push(q.language);
        account();
        missed[q.language] = 0;
        if (afterLanguage()) return;
        row.state = failedIds.has(id) ? "failed" : "played";
        if (
          row.state === "played" &&
          order.value.every((lang) => q.heard.includes(lang))
        ) {
          flow?.played.add(id);
          p.completed?.(id);
        }
        q.position = 0;
        failures = 0;
        nextAfterEnd();
      };
      a.onerror = () => {
        if (token !== version || !a.error) return;
        failed(
          Object.assign(Error("Audio stream failed. Retry or skip."), {
            individual: a.error.code === 3,
          }),
        );
      };
      a.src =
        "/api/audio/" +
        clip +
        (profile.value ? "?device=" + profile.value.device : "");
      playback();
      lease = window.setInterval(() => {
        if (phase.value === "playing") {
          for (const r of q.rows.slice(
            q.index + 1,
            q.index + 1 + q.lookahead,
          )) {
            for (const uid of Object.values(ahead.get(r.id) ?? {}))
              void p
                .api("audio/" + uid + "/keep", {})
                .catch(() => ahead.delete(r.id));
          }
          void prepare();
        }
        void p.api("audio/" + clip + "/keep", {}).catch(() => {
          if (token === version) q.warning = "Unable to renew audio lease.";
        });
      }, 45000);
      if (
        follows() &&
        inQueueView() &&
        !p.items.some((item) => item.id === id)
      ) {
        await p.reveal(
          id,
          () => token === version && follows() && inQueueView(),
        );
        if (token !== version) return;
      }
      await playMedia(a, token);
    } catch (e) {
      if (token === version) failed(e);
    }
  }
  let pausedRefill = false;
  function toggle() {
    const a = player.value;
    if (phase.value === "between" || phase.value === "preparing") {
      if (phase.value === "between")
        remainingGap = Math.max(0, gapDue - performance.now());
      pausedRefill =
        phase.value === "between" &&
        !transition &&
        !q.rows[q.index + 1] &&
        !!flow?.more;
      clearTimeout(timer);
      if (phase.value === "between" && !transition && q.rows[q.index + 1]) {
        resetLanguage();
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
    if (phase.value === "paused" && pausedRefill) {
      pausedRefill = false;
      n.notice = "";
      phase.value = "between";
      const token = version;
      gapDue = performance.now() + remainingGap;
      timer = window.setTimeout(() => {
        if (version === token) void advance(token);
      }, remainingGap);
      remainingGap = 0;
      return true;
    }
    if (phase.value === "paused" && remainingGap > 0 && q.current) {
      phase.value = "between";
      n.notice = "";
      waitForLanguage(remainingGap);
      remainingGap = 0;
      return true;
    }
    if (!a || !clip) {
      if (q.current) void start(q.current, q.position, undefined, true);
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
    if (!q.current) {
      queueView = viewKey();
      resetLanguage();
    }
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
    flow?.seen.add(id);
    q.rows.splice(next ? q.index + 1 : q.rows.length, 0, row);
    if (!q.current) q.current = id;
    q.complete = false;
    q.persist();
    void prepare();
  }
  function remove(id: number) {
    if (id === q.current) return;
    if (preparing.value === id) n.withdraw();
    ahead.delete(id);
    q.rows = q.rows.filter((r) => r.id !== id);
    q.persist();
    void prepare();
  }
  async function run(id: number, force = false, temporary?: Mode) {
    if (force) {
      if (
        tracks(temporary ?? q.mode).some(
          (l) => (l === "zh" ? n.zhStatus : n.status)[id] === "generating",
        )
      ) {
        n.notice = "Wait for the current recording before regenerating.";
        return;
      }
      n.notice = "Regenerating…";
      n.previous = undefined;
      ahead.delete(id);
      try {
        for (const lang of tracks(temporary ?? q.mode))
          await n.narrate(id, lang, "regenerate");
        n.notice = "Narration regenerated.";
      } catch (e) {
        n.notice = (e as Error).message;
      }
      return;
    }
    if (
      !temporary &&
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
    if (q.rows.some((r) => r.id === id))
      void start(id, 0, undefined, false, temporary);
  }
  let proposedView = "";
  async function all(mode = "all") {
    if (collecting.value) return;
    const op = ++collection;
    collecting.value = true;
    try {
      const key = viewKey();
      const { list, more } = await q.snapshot(mode);
      const incoming = mode === "all" ? continuous(list, more) : undefined;
      if (op !== collection) return;
      if (key !== viewKey()) {
        q.warning = "View changed. Choose Play All again.";
        return;
      }
      if (q.rows.length && !q.complete) {
        proposedFlow = incoming;
        proposedView = key;
        proposal.value = list;
      } else {
        queueView = key;
        replace(list, incoming);
      }
    } catch (e) {
      if (op === collection) q.warning = (e as Error).message;
    } finally {
      if (op === collection) collecting.value = false;
    }
  }
  function replace(list: Track[], incoming?: typeof flow) {
    flow = list === proposal.value ? proposedFlow : incoming;
    proposedFlow = undefined;
    if (list === proposal.value) queueView = proposedView;
    proposal.value = undefined;
    positioned = undefined;
    ahead.clear();
    missed.en = missed.zh = 0;
    failedIds.clear();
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
    for (const item of merged) flow?.seen.add(item.id);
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
    ahead.clear();
    void prepare();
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
    shown,
    listeningMode,
    rate,
    zhSpeed,
    gap,
    strict,
    order,
    languageStep,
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
