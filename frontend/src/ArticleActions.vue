<script setup lang="ts">
import {
  Star,
  Check,
  MailOpen,
  ArrowUpRight,
  LoaderCircle,
  RefreshCw,
} from "@lucide/vue";
import { localTime, stamp, type Entry } from "./feed";
import type { Action } from "./useEntryActions";
const props = defineProps<{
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
