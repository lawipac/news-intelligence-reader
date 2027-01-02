<script setup lang="ts">
import { onMounted, ref } from "vue";
import { accountApi } from "./account";

type Policy = { enabled: boolean; trial?: boolean };
const policy = ref<Policy>();
const busy = ref(false);
const current = ref("");
const error = ref("");
onMounted(async () => {
  try {
    policy.value = await accountApi<Policy>("registration");
  } catch {
    // With the deployment switch off the registration routes do not exist.
    policy.value = undefined;
  }
});
function toggle(event: Event) {
  if (!(event.target as HTMLDetailsElement).open) current.value = "";
}
async function change() {
  if (!policy.value || busy.value) return;
  busy.value = true;
  error.value = "";
  try {
    policy.value = await accountApi<Policy>("manage/registration/trial", {
      enabled: !policy.value.enabled,
      current: current.value,
    });
  } catch (e) {
    error.value = (e as Error).message;
  } finally {
    current.value = "";
    busy.value = false;
  }
}
</script>
<template>
  <details v-if="policy" @toggle="toggle">
    <summary>
      {{ policy.trial === false ? "Registration · @lawipac.com" : "Private registration trial" }} · {{ policy.enabled ? "Open" : "Closed" }}
    </summary>
    <p>
      {{ policy.trial === false ? "Only verified @lawipac.com addresses can register." : "Only the configured recipient can register." }} Changing this setting cancels
      pending verification codes.
    </p>
    <form @submit.prevent="change">
      <label
        >Confirm administrator password
        <input
          type="password"
          v-model="current"
          required
          autocomplete="current-password"
        />
      </label>
      <button :disabled="busy" class="primary">
        {{ policy.enabled ? "Close" : "Open" }} {{ policy.trial === false ? "registration" : "trial" }}
      </button>
      <p v-if="error" role="alert">{{ error }}</p>
    </form>
  </details>
</template>
