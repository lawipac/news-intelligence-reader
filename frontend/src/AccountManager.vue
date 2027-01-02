<script setup lang="ts">
import { defineAsyncComponent, onMounted, ref, computed } from "vue";
import {
  deployed,
  accountApi,
  profile,
  navigate,
  resetTabs,
  managementVersion,
} from "./account";
import "./management.css";
const RegistrationAdmin = import.meta.env.MODE === "registration"
  ? defineAsyncComponent(() => import("./RegistrationAdmin.vue"))
  : null;
import { registrationReview } from "./account";
const TrialControl = import.meta.env.MODE === "accounts"
  ? defineAsyncComponent(() => import("./TrialControl.vue"))
  : null;
type User = {
  id: number;
  username: string;
  is_admin: boolean;
  bytes: number;
  devices: number;
  enabled: boolean;
};
type Log = {
  at: number;
  actor: number;
  operation: string;
  target: number;
  outcome: string;
};
type UpdateEvent = { state: string; at?: number; revision?: string };
type ServiceReport = {
  deployment?: UpdateEvent & {
    dependencies?: Record<string, boolean>;
    automatic?: boolean;
    rollback?: boolean;
    update?: boolean;
    history: UpdateEvent[];
  };
  providers: { name: string; state: string }[];
  revision: string;
};
const report = ref<ServiceReport>();
const checking = ref(false);
const serviceError = ref("");
async function inspectServices() {
  if (checking.value) return;
  checking.value = true;
  serviceError.value = "";
  report.value = undefined;
  try {
    report.value = await accountApi<ServiceReport>("services");
  } catch {
    serviceError.value = "Unable to check services.";
  } finally {
    checking.value = false;
  }
}
const props = defineProps<{ admin?: boolean }>();
const me = ref<User & { timezone: string; language: string }>(),
  users = ref<User[]>([]),
  logs = ref<Log[]>([]);
const busy = ref(false),
  error = ref(""),
  note = ref(""),
  query = ref(""),
  action = ref(""),
  target = ref<User>();
const current = ref(""),
  password = ref(""),
  confirm = ref(""),
  username = ref(""),
  adminRole = ref(false),
  enabled = ref(false);
const rows = computed(() =>
  users.value.filter((u) =>
    u.username.toLowerCase().includes(query.value.toLowerCase()),
  ),
);
const needsPassword = computed(() =>
  ["reset", "password", "create"].includes(action.value),
);
const labels: Record<string, string> = {
  create: "Create user",
  role: "Change administrator role",
  sessions: "Revoke all Reader sessions",
  access: "Change Reader access",
  reset: "Reset password",
  password: "Change password",
  disconnect: "Disconnect Reader",
  repair: "Repair connection",
  profile: "Save profile",
};
function select(key: string, u?: User) {
  action.value = key;
  target.value = u;
  adminRole.value = !!u?.is_admin;
  enabled.value = !!u?.enabled;
  current.value =
    password.value =
    confirm.value =
    username.value =
    note.value =
    error.value =
      "";
}
async function run(save = false) {
  if (busy.value) return;
  busy.value = true;
  error.value = note.value = "";
  try {
    if (save) {
      if (needsPassword.value && password.value !== confirm.value)
        throw Error("Passwords must match.");
      const a = action.value;
      const result = await accountApi<{ logout: boolean }>(
        "manage/account/" + a,
        a === "profile"
          ? { language: me.value?.language, timezone: me.value?.timezone }
          : {
              current: current.value,
              target: target.value?.id,
              password: password.value,
              username: username.value,
              admin: adminRole.value,
              enabled: enabled.value,
            },
      );
      if (result.logout) {
        resetTabs();
        return;
      }
      select("");
      note.value = "Confirmed";
    }
    if (props.admin) {
      users.value = await accountApi<User[]>("manage/users");
      logs.value = await accountApi<Log[]>("manage/audit");
    } else {
      me.value = await accountApi("manage/profile");
      if (!save) note.value = "Connection verified";
    }
  } catch (e) {
    error.value = (e as Error).message;
    if (props.admin) {
      users.value = [];
      logs.value = [];
    }
  } finally {
    busy.value = false;
    current.value = password.value = confirm.value = "";
  }
}
onMounted(() => run());
</script>
<template>
  <div :class="['manage', { directory3h: admin }]">
    <div class="line" v-if="admin">
      <h1>Administration</h1>
      <a href="/" @click="navigate($event, '/')">Back to Reader</a>
    </div>
    <RegistrationAdmin v-if="admin && registrationReview && !action" />
    <TrialControl v-if="admin && TrialControl && !action" />
    <details v-if="admin && deployed && !action">
      <summary>Reader build and AI services</summary>
      <button type="button" :disabled="checking" @click="inspectServices">
        {{ checking ? "Checking…" : "Check services" }}
      </button>
      <div role="status" style="overflow-wrap: anywhere">
        {{ serviceError }}
        <template v-if="report">
          <section
            v-if="report.deployment"
            class="deployment"
            aria-label="Deployment status"
          >
            <div class="line">
              <h2>Deployment</h2>
              <strong
                :class="{ warn: report.deployment.state !== 'healthy' }"
                >{{ report.deployment.state }}</strong
              >
            </div>
            <p>
              Reader {{ managementVersion }} ·
              <code :title="report.revision">{{
                report.revision.slice(0, 12)
              }}</code>
            </p>
            <template v-if="report.deployment.at">
              <p
                v-if="['deferred', 'overdue'].includes(report.deployment.state)"
              >
                Waiting for playback or background work to finish.
              </p>
              <p>
                Last check
                {{ new Date(report.deployment.at * 1000).toLocaleString() }}
              </p>
              <p>
                Automatic updates
                {{ report.deployment.automatic ? "on" : "off" }} ·
                {{
                  report.deployment.update
                    ? "Update pending"
                    : "No pending update"
                }}
                · Rollback
                {{ report.deployment.rollback ? "available" : "unavailable" }}
              </p>
              <div class="dependency-grid">
                <div
                  v-for="(available, name) in report.deployment.dependencies"
                  :key="name"
                >
                  <small>{{ name }}</small><br />
                  <strong :class="{ warn: !available }">{{
                    available ? "Reachable" : "Unavailable"
                  }}</strong>
                </div>
              </div>
              <details v-if="report.deployment.history.length">
                <summary>Deployment history</summary>
                <ol>
                  <li
                    v-for="(item, index) in report.deployment.history"
                    :key="index"
                  >
                    {{ new Date((item.at ?? 0) * 1000).toLocaleString() }} ·
                    {{ item.state }} · {{ item.revision?.slice(0, 12) }}
                  </li>
                </ol>
              </details>
            </template>
          </section>
          <p v-else>Build {{ report.revision }}</p>
          <h2>Current Studio checks</h2>
          <p v-for="provider in report.providers" :key="provider.name">
            {{ provider.name }} · {{ provider.state }}
          </p>
        </template>
      </div>
    </details>
    <fieldset :disabled="busy">
      <p role="status">{{ busy ? "Checking…" : note }}</p>
      <p v-if="error" role="alert">{{ error }}</p>
      <template v-if="admin && !action">
        <p>
          {{ users.length }} users ·
          {{ users.filter((u) => u.enabled).length }} with Reader access ·
          {{ users.reduce((n, u) => n + u.devices, 0) }} sessions ·
          {{ (users.reduce((n, u) => n + u.bytes, 0) / 1048576).toFixed(1) }} MB
          audio
        </p>
        <div class="management-actions">
          <input
            placeholder="Find user"
            aria-label="Find user"
            v-model="query"
          /><button v-if="!deployed" class="primary" @click="select('create')">
            Create user</button
          ><button @click="run()">Refresh directory</button>
        </div>
        <div class="line" v-for="u in rows" :key="u.id">
          <div class="grow">
            <strong>{{ u.username }}</strong> · #{{ u.id
            }}<small
              >{{ u.is_admin ? "Administrator" : "Standard" }} · Reader
              {{ u.enabled ? "enabled" : "disabled" }} ·
              {{ u.devices }} sessions ·
              {{ (u.bytes / 1048576).toFixed(1) }} MB</small
            >
          </div>
          <template v-if="u.username !== profile?.username"
            ><button @click="select('access', u)">Access</button
            ><button v-if="!deployed" @click="select('role', u)">Role</button
            ><button v-if="!deployed" @click="select('reset', u)">
              Reset password</button
            ><button @click="select('sessions', u)">
              Revoke sessions
            </button></template
          >
        </div>
        <details>
          <summary>Recent activity</summary>
          <div class="line" v-for="(l, i) in logs" :key="i">
            {{ new Date(l.at * 1000).toLocaleString() }} · #{{ l.actor }} ·
            {{ l.operation }} · #{{ l.target }} · {{ l.outcome }}
          </div>
        </details>
      </template>
      <template v-if="!admin && (!action || action === 'profile')">
        <button @click="run()">Check connection</button>
        <form
          v-if="me"
          @submit.prevent="
            select('profile');
            run(true);
          "
        >
          <strong
            >{{ me.username }} · #{{ me.id }} ·
            {{ me.is_admin ? "Administrator" : "Standard user" }}</strong
          >
          <label
            >Miniflux language<select v-model="me.language">
              <option
                v-for="lang in ['en_US', 'zh_CN', 'de_DE', 'fr_FR']"
                :key="lang"
              >
                {{ lang }}
              </option>
            </select></label
          >
          <label
            >Time zone<select v-model="me.timezone">
              <option
                v-for="tz in [
                  'UTC',
                  'Europe/London',
                  'Australia/Sydney',
                  'America/New_York',
                  'Asia/Shanghai',
                ]"
                :key="tz"
              >
                {{ tz }}
              </option>
            </select></label
          >
          <button class="primary">Save profile</button>
        </form>
        <div class="management-actions">
          <button
            v-for="k in deployed ? [] : ['password', 'repair', 'disconnect']"
            :key="k"
            @click="select(k)"
          >
            {{ labels[k] }}
          </button>
        </div>
      </template>
      <form v-if="action && action !== 'profile'" @submit.prevent="run(true)">
        <h2>
          {{ labels[action] }} ·
          {{ target?.username || username || profile?.username }}
        </h2>
        <p v-if="action === 'disconnect'">
          Forget this Reader connection and sign out all devices. Recordings and
          upstream keys are preserved.
        </p>
        <p v-if="['reset', 'password', 'role', 'sessions'].includes(action)">
          This will end the affected user’s Reader sessions.
        </p>
        <label v-if="action === 'create'"
          >Username<input v-model.trim="username" required maxlength="128"
        /></label>
        <label v-if="['role', 'create'].includes(action)"
          ><input type="checkbox" v-model="adminRole" /> Miniflux
          administrator</label
        >
        <label v-if="['access', 'create'].includes(action)"
          ><input type="checkbox" v-model="enabled" /> Allow Reader
          access</label
        >
        <p v-if="action === 'access'">
          Disabling access signs out this user and pauses preparation. Their
          Miniflux account and saved data remain intact.
        </p>
        <template v-if="needsPassword"
          ><label
            >New password<input
              required
              minlength="6"
              type="password"
              autocomplete="new-password"
              v-model="password" /></label
          ><label
            >Repeat new password<input
              required
              type="password"
              autocomplete="new-password"
              v-model="confirm" /></label
        ></template>
        <label
          >Your current password<input
            type="password"
            autocomplete="current-password"
            required
            v-model="current"
        /></label>
        <div class="management-actions">
          <button class="primary">
            Confirm {{ labels[action]?.toLowerCase() }}</button
          ><button
            type="button"
            @click="
              select('');
              run();
            "
          >
            Cancel
          </button>
        </div>
      </form>
    </fieldset>
  </div>
</template>
