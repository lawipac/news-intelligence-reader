<script setup lang="ts">
import { ref } from "vue";
import {
  UserRound,
  Shield,
  Monitor,
  LogOut,
  X,
  ChevronLeft,
} from "@lucide/vue";
import {
  management,
  registrationReview,
  deployed,
  profile,
  navigate,
  accountApi,
  signOut,
} from "./account";
const emit = defineEmits<{ manage: [] }>();
const panel = ref<HTMLDialogElement>(),
  view = ref("Account"),
  error = ref("");
type Device = { device: string; started: number; expires: number };
const devices = ref<Device[]>([]),
  pending = ref(false);
async function open(page = "Account") {
  view.value = page;
  error.value = "";
  devices.value = [];
  panel.value?.showModal();
  pending.value = true;
  try {
    if (page === "Devices")
      devices.value = await accountApi<Device[]>("devices");
  } catch (e) {
    error.value = (e as Error).message;
  } finally {
    pending.value = false;
  }
}
async function remove(id: string) {
  try {
    await accountApi("devices/" + id, {}, "DELETE");
    await open("Devices");
  } catch {
    error.value = "Could not disconnect this device.";
  }
}
async function exit(all = false) {
  if (all && !confirm("Sign out of all Reader sessions for this account?"))
    return;
  try {
    await signOut(all);
  } catch {
    error.value = "Sign out failed. Please retry.";
  }
}
</script>
<template>
  <button
    v-if="profile"
    class="badge ml-auto"
    aria-label="Account menu"
    aria-haspopup="dialog"
    @click="open()"
  >
    <UserRound /><span :title="profile.username">{{ registrationReview ? profile.username.split("@")[0] : profile.username }}</span>
  </button>
  <dialog ref="panel" class="account" :aria-label="view" @keydown.stop>
    <div class="flex items-center gap-2">
      <button
        v-if="view !== 'Account'"
        aria-label="Back to account"
        @click="open()"
      >
        <ChevronLeft />
      </button>
      <h2>{{ view }}</h2>
      <button
        aria-label="Close account"
        class="ml-auto"
        @click="panel?.close()"
      >
        <X />
      </button>
    </div>
    <p v-if="error" role="alert">{{ error }}</p>
    <p v-if="pending">Checking access…</p>
    <template v-else-if="view === 'Account'">
      <section>
        <b>{{ profile?.username }}</b> ·
        {{ profile?.admin ? "Administrator" : "Standard user" }}
        <p v-if="deployed">Miniflux · Live</p>
        <p v-else>Synthetic library · Silent audio · Miniflux disconnected</p>
      </section>
      <button @click="open('Devices')"><Monitor />Connected devices</button>
      <button
        v-if="management"
        @click="
          panel?.close();
          emit('manage');
        "
      >
        Profile and security</button
      ><a
        v-if="profile?.admin"
        href="/admin"
        @click="navigate($event, '/admin')"
        ><Shield />Administration</a
      >
      <button @click="exit()"><LogOut />Sign out</button>
      <button @click="exit(true)">Sign out all devices</button>
    </template>
    <template v-else-if="view === 'Devices'">
      <section v-for="d in devices" :key="d.device">
        <b>{{
          d.device === profile?.device ? "This session" : "Other session"
        }}</b>
        <p>
          Started {{ new Date(d.started * 1000).toLocaleString() }}<br />Expires
          {{ new Date(d.expires * 1000).toLocaleString() }}
        </p>
        <button v-if="d.device !== profile?.device" @click="remove(d.device)">
          Disconnect
        </button>
      </section>
    </template>
  </dialog>
</template>
<style scoped>
.account {
  width: min(420px, 94vw);
  padding: 18px;
  max-height: 90dvh;
}
h2 {
  font-weight: 650;
  font-size: 1.25rem;
}
section {
  border-block: 1px solid var(--line);
  padding: 12px 0;
  margin: 10px 0;
}
p {
  font-size: 0.88rem;
  color: #afc1d3;
}
.account > button,
.account > a {
  width: 100%;
  padding-inline: 8px;
}
.badge span {
  max-width: 10ch;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
@media (max-width: 520px) {
  .badge span {
    display: none;
  }
  .badge {
    padding: 6px;
  }
}
</style>
