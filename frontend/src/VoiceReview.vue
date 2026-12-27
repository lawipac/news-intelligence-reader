<script setup lang="ts">
import { prefs, deviceHeaders, multi } from "./account";

import { ref, onMounted, onUnmounted, computed } from "vue";
type Rule = { word: string; sound: string; enabled: boolean };
const index = ref(0),
  samples = ref<{ group: string; text: string }[]>([]),
  message = ref(""),
  pending = ref(false);
const audio = ref<HTMLAudioElement>();
const key = "sample.3f.pronunciation";
const rules = ref<Rule[]>(JSON.parse(prefs.getItem(key) || "[]"));
const ratings = ref<Record<number, string>>(
  JSON.parse(prefs.getItem(key + ".ratings") || "{}"),
);
const enabled = computed(() =>
  Object.fromEntries(
    rules.value
      .filter((r) => r.enabled)
      .map((r) => [r.word.trim(), r.sound.trim()]),
  ),
);
let url = "";
function stop() {
  audio.value?.pause();
  if (audio.value) {
    audio.value.removeAttribute("src");
    audio.value.load();
  }
  if (url) URL.revokeObjectURL(url);
  url = "";
}
onUnmounted(stop);
onMounted(async () => {
  try {
    const r = await fetch("/api/voice-review", { headers: deviceHeaders() });
    if (r.ok) samples.value = await r.json();
  } catch {
    message.value = "Unable to load samples.";
  }
});
function valid() {
  if (
    rules.value.some((r) => !r.word.trim() || !r.sound.trim()) ||
    new Set(rules.value.map((r) => r.word.trim())).size !== rules.value.length
  ) {
    message.value = "Enter distinct phrases and pronunciations.";
    return false;
  }
  return true;
}
async function play(preview: boolean) {
  if (preview && !valid()) return;
  pending.value = true;
  message.value = "";
  stop();
  try {
    const r = await fetch(
      "/api/voice-review/" + index.value,
      preview
        ? {
            method: "POST",
            headers: {
              "x-reader": "1",
              ...deviceHeaders(),
              "content-type": "application/json",
            },
            body: JSON.stringify({ rules: enabled.value }),
          }
        : { headers: deviceHeaders() },
    );
    if (!r.ok) throw Error();
    url = URL.createObjectURL(await r.blob());
    if (audio.value) {
      audio.value.src = url;
      await audio.value.play();
    }
  } catch {
    message.value =
      "Audio unavailable. Check the sample library or Mandarin Studio.";
  } finally {
    pending.value = false;
  }
}
function save() {
  if (!valid()) return;
  prefs.setItem(key, JSON.stringify(rules.value));
  message.value = multi
    ? "Preview rules saved for this account."
    : "Saved for future previews in this browser.";
}
function rate(value: string) {
  ratings.value[index.value] = value;
  prefs.setItem(key + ".ratings", JSON.stringify(ratings.value));
}
function download() {
  const link = document.createElement("a");
  link.href = URL.createObjectURL(
    new Blob(
      [
        JSON.stringify(
          {
            samples: samples.value,
            ratings: ratings.value,
            rules: rules.value,
          },
          null,
          2,
        ),
      ],
      { type: "application/json" },
    ),
  );
  link.download = "pronunciation-review.json";
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 1000);
}
</script>
<template>
  <details v-if="samples.length" class="audition">
    <summary>
      Pronunciation review · {{ Object.keys(ratings).length }} /
      {{ samples.length }}
    </summary>
    <fieldset :disabled="pending">
      <legend>Mandarin · zm_yunyang</legend>
      <button
        :disabled="!index"
        @click="
          stop();
          index--;
        "
      >
        Previous
      </button>
      <select aria-label="Voice sample" v-model="index" @change="stop">
        <option v-for="(sample, i) in samples" :key="i" :value="i">
          {{ i + 1 }} · {{ sample.group }}
        </option>
      </select>
      <button
        :disabled="index === samples.length - 1"
        @click="
          stop();
          index++;
        "
      >
        Next
      </button>
      <p lang="zh-CN">{{ samples[index].text }}</p>
      <button @click="play(false)">Play original</button>
      <button @click="play(true)">Preview exceptions</button>
      <audio controls ref="audio" aria-label="Voice review"></audio>
      <button
        v-for="v in ['Good', 'Needs work', 'Unsure']"
        :key="v"
        :aria-pressed="ratings[index] === v"
        @click="rate(v)"
      >
        {{ v }}
      </button>
      <p>
        Exceptions are case-sensitive. Longer phrases take priority. Previews
        leave recordings and Studio settings intact.
      </p>
      <div v-for="(r, i) in rules" :key="i">
        <input aria-label="Enabled" type="checkbox" v-model="r.enabled" />
        <input
          aria-label="Phrase"
          placeholder="Phrase"
          maxlength="32"
          v-model="r.word"
        />
        <input
          aria-label="Say as"
          placeholder="Say as"
          maxlength="60"
          v-model="r.sound"
        />
        <button @click="rules.splice(i, 1)">Remove</button>
      </div>
      <button
        :disabled="rules.length >= 60"
        @click="rules.push({ word: '', sound: '', enabled: true })"
      >
        Add exception
      </button>
      <button @click="save">Save preview rules</button>
      <button @click="download">Export review</button>
    </fieldset>
    <p role="status">{{ pending ? "Preparing…" : message }}</p>
  </details>
</template>
<style scoped>
.audition {
  margin-block: 1rem;
}
summary {
  cursor: pointer;
}
fieldset {
  min-width: 0;
  padding: 0.5rem;
  border: 1px solid #64748b;
}
audio {
  display: block;
  width: 100%;
  margin: 0.5rem 0;
}
input:not([type="checkbox"]) {
  width: 9rem;
}
button,
input,
select {
  margin: 0.2rem;
  padding: 0.4rem;
  max-width: 100%;
}
button[aria-pressed="true"] {
  background: #27679b;
  color: white;
}
p[lang] {
  font-size: 1.2rem;
}
</style>
