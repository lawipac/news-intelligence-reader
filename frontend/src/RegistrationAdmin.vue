<script setup lang="ts">
import { ref, onMounted } from "vue";
import { accountApi } from "./account";
type State = {
  enabled: boolean;
  domains: string[];
  version: number;
  versions: number[];
  delivery: string;
  sources: { id: number; username: string }[];
  activity: { event: string; actor: number | null; at: number }[];
  accounts: {
    email: string;
    state: string;
    version: number;
    verified: number;
  }[];
};
type Preview = {
  xml: string;
  categories: { id: number; title: string }[];
  feeds: { category: number; title: string; url: string }[];
};
const state = ref<State>(),
  busy = ref(false),
  error = ref(""),
  notice = ref(""),
  domains = ref(""),
  enabled = ref(false),
  to = ref("review@lawipac.com"),
  source = ref(1),
  version = ref(1),
  xml = ref(""),
  preview = ref<Preview>();
const endpoint = "manage/registration";
async function run(action = "", data?: object) {
  if (busy.value) return;
  error.value = notice.value = "";
  busy.value = true;
  try {
    if (action === "/template/preview") {
      preview.value = undefined;
      preview.value = await accountApi<Preview>(endpoint + action, data);
      xml.value = preview.value.xml;
    } else {
      const result = await accountApi<State>(endpoint + action, data);
      state.value = result;
      enabled.value = result.enabled;
      domains.value = result.domains.join(", ");
      version.value = result.version;
      if (action)
        notice.value =
          action === "/test"
            ? "Delivered to mock SMTP."
            : action === "/settings"
              ? "Registration settings saved."
              : "Published version " + result.version + ".";
      if (action === "/template/publish") preview.value = undefined;
    }
  } catch (e) {
    error.value = (e as Error).message;
  } finally {
    busy.value = false;
  }
}
onMounted(() => run());
function save() {
  if (!preview.value) return;
  const file = URL.createObjectURL(
    new Blob([preview.value.xml], { type: "application/xml" }),
  );
  const link = document.createElement("a");
  link.href = file;
  link.download = "starter.opml";
  link.click();
  setTimeout(() => URL.revokeObjectURL(file), 1000);
}
async function load(event: Event) {
  const file = (event.target as HTMLInputElement).files?.[0];
  if (!file) return;
  if (file.size > 524288) {
    error.value = "Choose a file under 512 KiB.";
    return;
  }
  xml.value = await file.text();
  await run("/template/preview", { xml: xml.value });
}
</script>
<template>
  <details class="reg">
    <summary>
      Registration · {{ state?.enabled ? "Open" : "Closed" }} · Offline review
    </summary>
    <p v-if="error" role="alert">{{ error }}</p>
    <p v-if="notice" role="status">{{ notice }}</p>
    <fieldset v-if="state" :disabled="busy">
      <label
        ><input type="checkbox" v-model="enabled" /> Allow new accounts</label
      >
      <label>Allowed email domains<input v-model="domains" /></label>
      <p>
        Separate exact domains with commas. Saving cancels pending codes and
        verification sessions. Existing accounts keep access.
      </p>
      <button
        class="primary"
        @click="run('/settings', { enabled, domains: domains.split(',') })"
      >
        Save registration settings
      </button>
      <h2>Email delivery</h2>
      <p>{{ state.delivery }}</p>
      <label>Test recipient<input type="email" v-model="to" /></label>
      <button @click="run('/test', { email: to })">Send test email</button>
      <h2>Starter library · v{{ state.version }}</h2>
      <p>
        Preview a snapshot, then publish for future registrations. To restore a
        previous version, preview and publish it again.
      </p>
      <div class="choices">
        <select v-model="version" aria-label="Starter version">
          <option v-for="v in state.versions" :value="v" :key="v">
            Version {{ v }}
          </option>
        </select>
        <button @click="run('/template/preview', { version })">
          Preview version
        </button>
        <select v-model="source" aria-label="Snapshot source">
          <option v-for="s in state.sources" :value="s.id" :key="s.id">
            {{ s.username }}
          </option>
        </select>
        <button @click="run('/template/preview', { source })">
          Capture subscriptions
        </button>
      </div>
      <label
        >Import OPML<input type="file" accept=".xml,.opml" @change="load"
      /></label>
      <label
        >Edit categories and feeds in OPML<textarea
          rows="5"
          v-model="xml"
          @input="preview = undefined"
        />
      </label>
      <button @click="run('/template/preview', { xml })">
        Preview changes
      </button>
      <template v-if="preview">
        <strong
          >{{ preview.categories.length }} categories ·
          {{ preview.feeds.length }} feeds</strong
        >
        <details v-for="c in preview.categories" :key="c.id">
          <summary>{{ c.title }}</summary>
          <p
            v-for="f in preview.feeds.filter((f) => f.category === c.id)"
            :key="f.url"
          >
            {{ f.title }} · {{ f.url }}
          </p>
        </details>
        <div class="choices">
          <button @click="save">Export OPML</button>
          <button
            class="primary"
            @click="run('/template/publish', { xml: preview.xml })"
          >
            Publish starter library
          </button>
        </div>
      </template>
      <h2>Recent registrations</h2>
      <p v-if="!state.accounts.length">No registrations yet.</p>
      <p v-for="a in state.accounts" :key="a.email">
        {{ a.email }} · {{ a.state }} ·
        {{ a.version ? "v" + a.version : "Empty" }} ·
        {{ new Date(a.verified * 1000).toLocaleString() }}
      </p>
      <details>
        <summary>Activity · retained for 90 days</summary>
        <button @click="run()">Refresh activity</button>
        <p v-for="(a, i) in state.activity" :key="i">
          {{ new Date(a.at * 1000).toLocaleString() }} · {{ a.event }}
          {{ a.actor ? "· #" + a.actor : "" }}
        </p>
      </details>
    </fieldset>
  </details>
</template>
<style scoped>
.reg {
  overflow-wrap: anywhere;
  min-width: 0;
}
fieldset {
  display: grid;
  gap: 0.7rem;
  min-width: 0;
  padding: 1rem 0;
}
h2 {
  font-size: 1.1rem;
  font-weight: 600;
  margin-top: 1rem;
}
p {
  color: #bdcfdd;
  font-size: 0.93rem;
}
input:not([type="checkbox"]),
textarea {
  display: block;
  width: 100%;
  margin-top: 6px;
}
textarea {
  color: inherit;
  background: #151c24;
  padding: 0.5rem;
  border: 1px solid var(--line);
  border-radius: 0.5rem;
}
.choices {
  display: flex;
  flex-wrap: wrap;
  gap: 0.5rem;
}
button,
select {
  max-width: 100%;
  justify-self: start;
}
[role="alert"] {
  color: #ffb798;
}
[role="status"] {
  color: #86e1cc;
}
</style>
