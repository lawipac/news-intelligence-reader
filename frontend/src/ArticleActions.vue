<script setup lang="ts">
import {
  ListPlus,
  Play,
  Pause,
  TriangleAlert,
  Star,
  Check,
  MailOpen,
  ArrowUpRight,
  LoaderCircle,
  RefreshCw,
} from "@lucide/vue";
import { localTime, stamp, type Entry } from "./feed";
import { modes, type Mode } from "./useListeningQueue";
import type { Action } from "./useEntryActions";
import { computed, ref } from "vue";
const options = ref(false);
const props = defineProps<{
  audio?: {
    q: { mode: Mode };
    zhStatus: Record<number, string>;
    mandarin?: boolean;
    zhDetails?: Record<number, string>;
    run: (id: number, force?: boolean, mode?: Mode) => void;
    add: (id: number, next?: boolean) => void;
    preparing?: number;
    details?: Record<number, string>;
    status: Record<number, string>;
    active?: number;
    paused: boolean;
  };
  item: Entry;
  editable: boolean;
  blocked: boolean;
  pending?: { id: number; action: Action };
  uncertain: boolean;
}>();
defineEmits<{ act: [action: Action] }>();
function working(action: Action) {
  return props.pending?.id === props.item.id && props.pending.action === action;
}
function label(action: "star" | "status") {
  const e = props.item;
  if (action === "star")
    return e.starred ? "Unstar article (S)" : "Star article (S)";
  return e.status === "read" ? "Mark as unread (M)" : "Mark as read (M)";
}
function history(action: "star" | "status") {
  const h = props.item.activity ?? {};
  const pairs =
    action === "star"
      ? [
          ["Starred", h.star],
          ["Unstarred", h.unstar],
        ]
      : [
          ["Read", h.read],
          ["Marked unread", h.unread],
          ["Retrieved", props.item.createdAt],
        ];
  return pairs
    .filter((pair) => pair[1])
    .map(([name, time]) => name + " " + localTime(time))
    .join("\n");
}
// A queue transition should invalidate only the former and current controls.
const isPlayingArticle = computed(() => props.audio?.active === props.item.id);
const primaryStatus = computed(() =>
  props.audio?.q.mode.startsWith("zh")
    ? props.audio.zhStatus[props.item.id]
    : props.audio?.status[props.item.id],
);
function playTitle() {
  const a = props.audio,
    id = props.item.id;
  if (primaryStatus.value === "generating") return "Generating narration";
  if (primaryStatus.value === "failed") return "Narration failed - retry";
  if (a?.status[id] === "outdated") return "Refresh outdated narration";
  if (a && isPlayingArticle.value)
    return a.paused ? "Resume narration" : "Pause narration";
  return primaryStatus.value === "cached"
    ? "Play cached narration"
    : a?.status[id] === "offline"
      ? "Play cached narration (freshness unknown)"
      : "Generate and play narration";
}
const actions = ["star", "status"] as const;
</script>
<template>
  <div class="article-meta meta">
    <div>
      <b>{{ item.sourceTitle }}</b>
      <span
        class="date"
        tabindex="0"
        :title="
          'Published ' +
          localTime(item.publishedAt) +
          ' · Retrieved ' +
          localTime(item.createdAt)
        "
        >{{ stamp(item.publishedAt).replace(/ (am|pm)$/i, "\u00a0$1") }}</span
      >
    </div>
    <div class="tools">
      <slot />
      <template v-if="audio">
        <div class="play-menu">
          <button
            aria-label="Queue actions"
            title="Queue actions"
            :aria-expanded="options"
            @click="options = !options"
          >
            <ListPlus />
          </button>
          <div v-if="options" class="play-options" @click="options = false">
            <template v-if="audio.mandarin">
              <button
                v-for="(label, mode) in modes"
                :key="mode"
                @click="audio.run(item.id, false, mode)"
              >
                Play {{ label }}
              </button>
              <button @click="audio.run(item.id, true, 'en')">
                Regenerate English
              </button>
              <button @click="audio.run(item.id, true, 'zh')">
                Regenerate Mandarin
              </button>
              <button @click="audio.run(item.id, true, 'en-zh')">
                Regenerate both
              </button>
            </template>
            <button style="width: auto" @click="audio.add(item.id, true)">
              Play next</button
            ><button style="width: auto" @click="audio.add(item.id)">
              Add to queue
            </button>
          </div>
        </div>
        <button
          class="voice-action"
          :class="primaryStatus"
          :disabled="blocked"
          :aria-label="playTitle()"
          :title="
            [playTitle(), audio.details?.[item.id], audio.zhDetails?.[item.id]]
              .filter(Boolean)
              .join('\n')
          "
          @click="audio.run(item.id)"
        >
          <LoaderCircle
            v-if="primaryStatus === 'generating'"
            class="animate-spin"
          /><TriangleAlert v-else-if="primaryStatus === 'failed'" /><Pause
            v-else-if="isPlayingArticle && !audio.paused"
          /><Play v-else />
        </button>
        <button
          :disabled="blocked || primaryStatus === 'generating'"
          aria-label="Regenerate narration without playing"
          title="Regenerate narration without playing (Shift + P)"
          @click="audio.run(item.id, true)"
        >
          <RefreshCw />
        </button>
      </template>
      <template v-if="editable">
        <button
          v-for="action in actions"
          :key="action"
          :aria-label="label(action)"
          :aria-description="history(action)"
          :aria-busy="working(action)"
          :aria-disabled="blocked || uncertain"
          @click="!blocked && !uncertain && $emit('act', action)"
        >
          <LoaderCircle v-if="working(action)" class="animate-spin" />
          <Star v-else-if="action === 'star'" :class="{ star: item.starred }" />
          <MailOpen v-else-if="item.status === 'read'" /><Check v-else />
          <span role="tooltip"
            >{{ label(action)
            }}<span v-if="history(action)">{{ history(action) }}</span></span
          >
        </button>
      </template>
      <template v-else>
        <span
          class="state-icon"
          role="img"
          :aria-label="
            (item.starred ? 'Starred' : 'Not starred') + ' · Read only'
          "
          tabindex="0"
          ><Star :class="{ star: item.starred }" /><span role="tooltip"
            >{{ item.starred ? "Starred" : "Not starred" }} · Read only</span
          ></span
        >
        <span
          class="state-icon"
          role="img"
          :aria-label="item.status + ' · Read only'"
          tabindex="0"
          ><MailOpen v-if="item.status === 'read'" /><Check v-else /><span
            role="tooltip"
            >{{ item.status === "read" ? "Read" : "Unread" }} · Read only</span
          ></span
        >
      </template>
      <a
        v-if="item.originalUrl"
        :href="blocked ? undefined : item.originalUrl"
        target="_blank"
        rel="noopener noreferrer"
        aria-label="Open original article in new tab (O)"
        :aria-disabled="blocked"
        ><ArrowUpRight /><span role="tooltip"
          >Open original article in new tab (O)</span
        ></a
      >
      <span
        v-else
        class="state-icon unavailable-link"
        role="link"
        tabindex="0"
        aria-disabled="true"
        aria-label="Original article unavailable. No safe publisher link was provided."
      >
        <ArrowUpRight /><span role="tooltip"
          >Original article unavailable. No safe publisher link was
          provided.</span
        >
      </span>
    </div>
  </div>
  <div v-if="uncertain" role="alert">
    State uncertain
    <button :disabled="blocked" @click="$emit('act', 'state')">
      <LoaderCircle v-if="working('state')" class="animate-spin" /><RefreshCw
        v-else
      />Check state
    </button>
  </div>
</template>
