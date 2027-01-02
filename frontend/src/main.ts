import { createApp } from "vue";
import App from "./App.vue";
import "./style.css";
if (
  [
    "registration",
    "playback",
    "reviewlive",
    "management",
    "multi",
    "accounts",
  ].includes(import.meta.env.MODE)
) {
  void import("./MultiGate.vue").then((m) =>
    createApp(m.default).mount("#app"),
  );
} else createApp(App).mount("#app");
