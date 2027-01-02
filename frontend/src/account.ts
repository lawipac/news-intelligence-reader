import { shallowRef } from "vue";
export const registrationReview = import.meta.env.MODE === "registration";
export const managementVersion = registrationReview ? "v3K.16"
    : import.meta.env.MODE === "accounts"
      ? "v3K.16" +
        (import.meta.env.READER_REVISION
          ? ` · ${import.meta.env.READER_REVISION}`
          : "")
      : "v3H.22";
export const staged = import.meta.env.MODE === "reviewlive";
export const deployed = staged || import.meta.env.MODE === "accounts";
export const playbackReview = import.meta.env.MODE === "playback";
export const management =
  registrationReview ||
  deployed ||
  playbackReview ||
  import.meta.env.MODE === "management";
export const multi =
  management || deployed || import.meta.env.MODE === "multi";
export type Profile = {
  username: string;
  admin: boolean;
  device: string;
  workspace: string;
  preferences: Record<string, string>;
};
export const profile = shallowRef<Profile>();
const tabs =
  multi && typeof BroadcastChannel !== "undefined"
    ? new BroadcastChannel("reader3g-auth")
    : null;
if (tabs) tabs.onmessage = () => location.reload();
export function resetTabs() {
  tabs?.postMessage("changed");
  location.reload();
}
export function navigate(event: MouseEvent, path: "/" | "/admin") {
  if (
    event.ctrlKey ||
    event.metaKey ||
    event.shiftKey ||
    event.altKey ||
    event.button !== 0
  )
    return;
  event.preventDefault();
  (event.currentTarget as HTMLElement).closest("dialog")?.close();
  history.pushState(null, "", path);
  window.dispatchEvent(new Event("reader-route"));
}
export function deviceHeaders(): Record<string, string> {
  return profile.value ? { "X-Reader-Device": profile.value.device } : {};
}
export async function accountApi<T>(
  path: string,
  body?: object,
  method = "POST",
): Promise<T> {
  const r = await fetch("/api/" + path, {
    method: body ? method : "GET",
    headers: {
      "X-Reader": "1",
      "Content-Type": "application/json",
      ...deviceHeaders(),
    },
    body: body ? JSON.stringify(body) : undefined,
    signal: AbortSignal.timeout(
      path.startsWith("registration/") ? 120000 : 10000,
    ),
  });
  if (r.status === 401 && profile.value) location.reload();
  const data = await r.json();
  if (!r.ok) throw Error(data.detail || "Service unavailable");
  return data;
}
export function scopeName(key: string) {
  return profile.value ? "3g." + profile.value.workspace + "." + key : key;
}
const shared = new Set([
  "reader.rate",
  "reader.barOpacity",
  "reader.searches",
  "reader.zhRate",
  "reader.mode",
  "reader.languageGap",
  "reader.strict",
  "reader.follow",
  "reader.translation.live",
  "reader.translation.live.auto",
  "reader.translation.sample",
  "reader.translation.sample.auto",
  "sample.3f.pronunciation",
  "sample.3f.pronunciation.ratings",
]);
let pending = Promise.resolve();
export const prefs = {
  getItem(key: string) {
    if (profile.value && shared.has(key))
      return profile.value.preferences[key] ?? null;
    return localStorage.getItem(scopeName(key));
  },
  setItem(key: string, value: string) {
    const p = profile.value;
    if (!p || !shared.has(key)) {
      localStorage.setItem(scopeName(key), value);
      return;
    }
    if (p.preferences[key] === value) return;
    p.preferences[key] = value;
    pending = pending
      .then(async () => {
        await accountApi("preferences", { [key]: value }, "PUT");
      })
      .catch(() => {
        window.dispatchEvent(new Event("preference-error"));
      });
  },
};
export async function signOut(all = false) {
  await pending;
  await accountApi("auth/logout" + (all ? "?all_devices=true" : ""), {});
  resetTabs();
}
