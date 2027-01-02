<script setup lang="ts">
import { defineAsyncComponent, ref, onMounted, nextTick } from "vue";
import { Newspaper, Eye, EyeOff, ShieldCheck } from "@lucide/vue";
import App from "./App.vue";
import People from "./AccountManager.vue";
import { managementVersion, management } from "./account";
import AdminReview from "./AdminReview.vue";
const Signup = import.meta.env.MODE === "registration" || import.meta.env.MODE === "accounts"
  ? defineAsyncComponent(() => import("./RegistrationForm.vue"))
  : null;
const registering = ref(false);
const open = ref(false);
const directory = ref(location.pathname === "/admin");
const readerMounted = ref(!directory.value);
let readerScroll = 0;
history.scrollRestoration = "manual";
async function route() {
  const admin = location.pathname === "/admin";
  if (admin === directory.value) return;
  if (admin) readerScroll = window.scrollY;
  else readerMounted.value = true;
  directory.value = admin;
  await nextTick();
  window.scrollTo(0, admin ? 0 : readerScroll);
}
window.addEventListener("reader-route", route);
window.addEventListener("popstate", route);
const signingIn = ref(false);
import {
  staged,
  deployed,
  accountApi,
  profile,
  resetTabs,
  type Profile,
} from "./account";
const name = ref(""),
  password = ref(""),
  remember = ref(false),
  visible = ref(false),
  busy = ref(true),
  error = ref("");
onMounted(async () => {
  if (Signup) {
    accountApi<{enabled:boolean}>("registration").then(p => open.value = p.enabled).catch(() => open.value = false);
  }
  try {
    profile.value = await accountApi<Profile>("auth/session");
  } catch (e) {
    if ((e as Error).message !== "Sign in required")
      error.value = "Cannot reach the Reader.";
  } finally {
    busy.value = false;
  }
  window.addEventListener("preference-error", () => {
    error.value = "Preference could not be saved. Check the connection.";
  });
  if (profile.value) {
    const check = async () => {
      try {
        const s = await accountApi<Profile>("auth/session");
        if (
          s.device !== profile.value?.device ||
          s.admin !== profile.value?.admin
        )
          location.reload();
      } catch {
        error.value = "Could not verify your session.";
      }
    };
    window.setInterval(check, 30000);
    window.addEventListener("focus", check);
  }
});
async function login() {
  if (busy.value) return;
  signingIn.value = true;
  busy.value = true;
  error.value = "";
  try {
    await accountApi("auth/login", {
      username: name.value,
      password: password.value,
      remember: remember.value,
    });
    resetTabs();
  } catch (e) {
    error.value =
      (e as Error).message === "Sign in required"
        ? "Check your username and password."
        : (e as Error).message;
  } finally {
    password.value = "";
    signingIn.value = false;
    busy.value = false;
  }
}
</script>
<template>
  <template v-if="profile"
    ><p v-if="error" role="alert">{{ error }}</p>
    <People v-if="directory && management" admin /><AdminReview
      v-else-if="directory" />
    <div v-if="readerMounted" :hidden="directory" class="reader-content">
      <App /></div
  ></template>
  <main v-else class="portal">
    <Signup v-if="Signup && registering" @back="registering=false"/>
    <form v-else class="login grid gap-4" @submit.prevent="login">
      <div class="flex items-center gap-3">
        <Newspaper class="brand" /><strong>News Intelligence Reader</strong>
      </div>
      <small v-if="deployed"
        >MINIFLUX ·
        {{ staged ? "LIVE REVIEW v3H.22" : managementVersion }}</small
      ><small v-else
        >OFFLINE REVIEW · {{ management ? managementVersion : "v3G.17" }}</small
      >
      <h1>Sign in</h1>
      <p v-if="deployed">Use your Miniflux username and password.</p>
      <p v-else>
        Use a synthetic account only. Miniflux is disconnected. Audio previews
        are silent.
      </p>
      <label
        >Username<input
          v-model.trim="name"
          required
          :autocomplete="deployed ? 'username' : 'off'"
          autocapitalize="none"
          maxlength="128"
      /></label>
      <label
        >Password<span class="secret"
          ><input
            v-model="password"
            :type="visible ? 'text' : 'password'"
            required
            autocomplete="off"
            maxlength="512" /><button
            type="button"
            :aria-label="visible ? 'Hide password' : 'Show password'"
            @click="visible = !visible"
          >
            <EyeOff v-if="visible" /><Eye v-else /></button></span
      ></label>
      <label class="flex items-center gap-2"
        ><input v-model="remember" type="checkbox" />Remember me for 30
        days</label
      >
      <p v-if="error" role="alert">{{ error }}</p>
      <p v-if="busy" role="status">
        {{
          signingIn
            ? "Signing in and verifying Reader access…"
            : "Checking session…"
        }}
      </p>
      <button class="primary justify-center" :disabled="busy">Sign in</button>
      <button v-if="Signup && open" type="button" :disabled="busy" @click="registering=true; password=''">Create account</button>
      <aside v-if="!deployed">
        <ShieldCheck />
        <div>
          <b>Review accounts</b><br />alice · administrator<br />bob or charlie
          · standard<br />Password for all · <code>reader-demo</code>
        </div>
      </aside>
    </form>
  </main>
</template>
<style scoped>
.reader-content:not([hidden]) {
  display: contents;
}
.portal {
  min-height: 100dvh;
  display: grid;
  align-items: center;
  padding: 1rem;
  background: radial-gradient(ellipse at top, #1b3044, transparent 65%);
}
.login {
  width: 100%;
  margin: 1rem auto;
  border-radius: 18px;
  box-shadow: 0 22px 80px #0003;
  padding: clamp(20px, 5vw, 34px);
}
h1 {
  font-size: 1.65rem;
  font-weight: 650;
  line-height: 1.15;
}
p,
aside {
  color: #bbcede;
  font-size: 0.9rem;
}
small,
code {
  color: #8adccd;
}
input:not([type="checkbox"]) {
  display: block;
  width: 100%;
  min-height: 44px;
  margin-top: 4px;
}
.secret {
  display: block;
  position: relative;
}
.secret button {
  position: absolute;
  right: 0;
  top: 0;
}
.secret input {
  padding-right: 46px;
}
aside {
  display: flex;
  align-items: baseline;
  gap: 10px;
  padding-top: 14px;
  border-top: 1px solid var(--line);
}
[role="alert"] {
  color: #ffb798;
}
</style>
