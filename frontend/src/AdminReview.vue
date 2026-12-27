<script setup lang="ts">
import { ref, onMounted } from "vue";
import { ArrowLeft, RefreshCw, ShieldCheck } from "@lucide/vue";
import { deployed, navigate, accountApi, profile } from "./account";
type Directory = {
  users: {
    id: number;
    username: string;
    is_admin: boolean;
    devices: number;
    provisioned: boolean;
  }[];
  bytes: number;
  busy: boolean;
  waiting: number;
};
const data = ref<Directory>(),
  error = ref(""),
  busy = ref(false);
async function refresh(force = false) {
  data.value = undefined;
  busy.value = true;
  error.value = "";
  try {
    data.value = await accountApi<Directory>(
      "admin/users" + (force ? "?refresh=true" : ""),
    );
  } catch (e) {
    data.value = undefined;
    error.value = (e as Error).message;
  } finally {
    busy.value = false;
  }
}
onMounted(() => refresh());
</script>

<template>
  <header class="flex items-center gap-3">
    <ShieldCheck class="brand" />
    <strong>Administration <small class="reader-version">v3G.17</small></strong>
    <a
      class="ml-auto"
      href="/"
      @click="navigate($event, '/')"
      aria-label="Back to Reader"
      ><ArrowLeft />Reader</a
    >
  </header>
  <main class="directory">
    <small v-if="deployed">MINIFLUX · READ ONLY</small
    ><small v-else>OFFLINE REVIEW · READ ONLY</small>
    <div class="flex items-center gap-2">
      <h1>Users</h1>
      <button class="badge ml-auto" :disabled="busy" @click="refresh(true)">
        <RefreshCw />Refresh
      </button>
    </div>
    <p>
      Signed in as {{ profile?.username }}.
      {{
        deployed
          ? "Only accounts enabled for this Reader are shown."
          : "These accounts and service metrics are synthetic."
      }}
    </p>
    <p v-if="error" role="alert">{{ error }}</p>
    <p v-if="busy" role="status">Checking administrator access…</p>
    <template v-if="data">
      <section aria-label="System overview">
        <div>
          Accounts<b>{{ data.users.length }}</b>
        </div>
        <div>
          Active sessions<b>{{
            data.users.reduce((n, u) => n + u.devices, 0)
          }}</b>
        </div>
        <div>
          Audio stored<b>{{ (data.bytes / 1e6).toFixed(1) }} MB</b>
        </div>
        <div>
          Jobs waiting<b>{{ data.waiting }}</b>
        </div>
      </section>
      <table aria-label="User directory">
        <thead>
          <tr>
            <th>User</th>
            <th>Role</th>
            <th>Reader</th>
            <th>Sessions</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="u in data.users" :key="u.id">
            <td>{{ u.username }}</td>
            <td :class="{ admin: u.is_admin }">
              {{ u.is_admin ? "Admin" : "User" }}
            </td>
            <td>{{ u.provisioned ? "Set up" : "Unused" }}</td>
            <td>{{ u.devices }}</td>
          </tr>
        </tbody>
      </table>
      <p>
        {{ deployed ? "Processing" : "Mock processing" }} is
        {{ data.busy ? "busy" : "idle" }}. An unused account gets a Reader
        workspace at first sign-in.
      </p>
    </template>
  </main>
</template>
<style scoped>
.directory {
  width: min(94%, 880px);
  margin: clamp(18px, 5vw, 60px) auto 50px;
}
small,
th,
a {
  color: var(--blue);
}
h1 {
  font-size: 2rem;
  font-weight: 660;
}
section {
  margin-block: 24px;
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 12px;
}
section div {
  background: #1d242d;
  padding: 16px;
  border: 1px solid var(--line);
  border-radius: 12px;
  font-size: 0.85rem;
  color: #b1c1d4;
}
b {
  display: block;
  color: #e5eaf0;
  font-size: 1.45rem;
}
p {
  color: #b7c9dd;
  font-size: 0.92rem;
  margin-top: 8px;
}
table {
  font-size: clamp(13px, 3.5vw, 15px);
  width: 100%;
  text-align: left;
  margin: 14px 0;
  background: #1a2028;
}
td,
th {
  border-bottom: 1px solid var(--line);
  padding: 11px 14px;
}
.admin {
  color: #8ce1d2;
}
@media (max-width: 600px) {
  section {
    grid-template-columns: repeat(2, 1fr);
  }
  td,
  th {
    padding: 9px 5px;
  }
}
</style>
