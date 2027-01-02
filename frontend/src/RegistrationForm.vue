<script setup lang="ts">
import { ref, onUnmounted, nextTick } from "vue";
import { Newspaper, ArrowLeft, MailOpen, Eye, EyeOff } from "@lucide/vue";
import { accountApi, resetTabs } from "./account";
defineEmits(["back"]);
const review = import.meta.env.MODE === "registration";
const step = ref(0),
  email = ref(""),
  code = ref(""),
  password = ref(""),
  confirm = ref(""),
  starter = ref(true),
  visible = ref(false);
const error = ref(""),
  working = ref(""),
  inbox = ref(""),
  remaining = ref(0),
  field = ref<HTMLInputElement>();
const timer = setInterval(() => {
  if (remaining.value > 0) remaining.value--;
}, 1000);
onUnmounted(() => clearInterval(timer));
async function act(action: string) {
  if (working.value) return;
  error.value = "";
  const data = { email: email.value.trim().toLowerCase() };
  working.value = "Checking your email…";
  try {
    if (action === "send") {
      await accountApi("registration/send", data);
      email.value = data.email;
      code.value = "";
      inbox.value = "";
      remaining.value = 60;
      step.value = 1;
    } else if (review && action === "inbox") {
      inbox.value = (
        await accountApi<{ body: string }>("registration/inbox", data)
      ).body;
    } else if (action === "verify") {
      await accountApi("registration/verify", { ...data, code: code.value });
      inbox.value = code.value = "";
      step.value = 2;
    } else {
      if (password.value !== confirm.value)
        throw Error("Passwords do not match.");
      if (new TextEncoder().encode(password.value).length > 72)
        throw Error("Use a password of at most 72 UTF-8 bytes.");
      working.value = starter.value
        ? "Creating your account and setting up subscriptions…"
        : "Creating your account…";
      await accountApi("registration/finish", {
        ...data,
        password: password.value,
        starter: starter.value,
      });
      resetTabs();
    }
  } catch (e) {
    error.value = (e as Error).message;
  } finally {
    if (action === "finish") password.value = confirm.value = "";
    working.value = "";
    await nextTick();
    field.value?.focus();
  }
}
</script>
<template>
  <form
    class="login signup"
    @submit.prevent="act(['send', 'verify', 'finish'][step])"
  >
    <div class="brandline">
      <Newspaper class="brand" /> News Intelligence Reader
    </div>
    <small
      >{{ review ? "OFFLINE REVIEW" : "PRIVATE TRIAL" }} · STEP
      {{ step + 1 }} OF 3</small
    >
    <h1>
      {{ ["Create account", "Check your email", "Set your password"][step] }}
    </h1>
    <template v-if="step === 0">
      <p v-if="review">
        Use a synthetic address such as river@lawipac.com. No email leaves this
        device.
      </p>
      <p v-else>
        Use your @lawipac.com email address. We’ll send you a six-digit code.
      </p>
      <label
        >Email address<input
          ref="field"
          type="email"
          v-model.trim="email"
          autocomplete="email"
          maxlength="128"
          required
          placeholder="name@lawipac.com"
      /></label>
    </template>
    <template v-else-if="step === 1">
      <p>
        Enter the six-digit code for <b>{{ email }}</b>. It expires in 10
        minutes.
      </p>
      <button
        v-if="review"
        type="button"
        class="mail"
        @click="act('inbox')"
        :disabled="!!working"
      >
        <MailOpen />Open mock inbox
      </button>
      <p class="message" v-if="inbox">{{ inbox }}</p>
      <label
        >Verification code<input
          ref="field"
          class="digits"
          v-model="code"
          inputmode="numeric"
          autocomplete="one-time-code"
          maxlength="6"
          pattern="[0-9]{6}"
          required
      /></label>
      <button
        type="button"
        :disabled="!!working || remaining > 0"
        @click="act('send')"
      >
        Resend code {{ remaining ? "in " + remaining + "s" : "" }}
      </button>
    </template>
    <template v-else>
      <p>
        {{ email }} verified. Use {{ review ? "a test" : "a" }} password of at
        least 15 characters and at most 72 UTF-8 bytes.
      </p>
      <label
        >New password<input
          ref="field"
          v-model="password"
          :type="visible ? 'text' : 'password'"
          autocomplete="new-password"
          minlength="15"
          maxlength="512"
          required
      /></label>
      <label
        >Confirm password<input
          v-model="confirm"
          :type="visible ? 'text' : 'password'"
          autocomplete="new-password"
          minlength="15"
          maxlength="512"
          required
      /></label>
      <button type="button" @click="visible = !visible">
        <EyeOff v-if="visible" /><Eye v-else />{{ visible ? "Hide" : "Show" }}
        passwords
      </button>
      <label class="starter"
        ><input type="checkbox" v-model="starter" /> Add recommended
        subscriptions</label
      >
      <p>
        {{
          starter
            ? "Copy the starter categories and feeds. Articles arrive after refresh."
            : "Start with an empty library."
        }}
      </p>
    </template>
    <p role="alert" v-if="error">{{ error }}</p>
    <p role="status" v-if="working">{{ working }}</p>
    <button class="primary" :disabled="!!working">
      {{ ["Send verification code", "Verify code", "Create account"][step] }}
    </button>
    <button
      v-if="step"
      type="button"
      :disabled="!!working"
      @click="
        step = 0;
        password = confirm = error = inbox = code = '';
      "
    >
      Start over
    </button>
    <button type="button" :disabled="!!working" @click="$emit('back')">
      <ArrowLeft />Back to sign in
    </button>
  </form>
</template>
<style scoped>
.signup {
  display: grid;
  gap: 14px;
  width: 100%;
  max-width: 450px;
  min-width: 0;
  margin: auto;
  padding: clamp(1rem, 5vw, 2rem);
  overflow-wrap: anywhere;
}
.brandline,
.starter {
  display: flex;
  align-items: center;
  gap: 10px;
  font-weight: 600;
}
h1 {
  font-size: 1.65rem;
  font-weight: 650;
}
small,
.mail {
  color: #89dece;
}
p {
  font-size: 0.92rem;
  color: #bfd0de;
}
input:not([type="checkbox"]) {
  display: block;
  width: 100%;
  min-height: 44px;
  margin-top: 5px;
}
.digits {
  letter-spacing: 0.4em;
  font-size: 1.3rem;
}
button {
  justify-content: center;
  gap: 8px;
}
.message {
  white-space: pre-line;
  background: #121b24;
  border-radius: 10px;
  padding: 12px;
}
[role="alert"] {
  color: #ffb798;
}
</style>
