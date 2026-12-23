# Interface design — proposed

A restrained dark editorial reader inspired by the owner's customized current layout, not a clone. Large headlines/excerpts take priority; navigation and playback controls support reading rather than compete with it.

## Desktop wireframe

```text
 News Intelligence Reader                                   Settings
 ┌────────────────────┬──────────────────────────────────────────────┐
 │ Unread             │ Business                       Refresh      │
 │ All articles       │ Sort: Published    Search                   │
 │ Starred            │ [Play all] [EN + 中文] [Title + excerpt]     │
 │                    ├──────────────────────────────────────────────┤
 │ Categories         │ Financial Times    2 hours ago              │
 │ AI & Technology    │ Headline of an article                      │
 │ Business           │ 中文标题                                     │
 │ CyberSecurity      │ An excerpt from this RSS entry.             │
 │ FactCheck          │ 中文摘要                                     │
 │ Fintech            │ [Play] [Star] [Mark read] [Original ↗]      │
 │ Infrastructure     │ -------------------------------------------- │
 │ Sydney and Life    │ Next article                                │
 └────────────────────┴──────────────────────────────────────────────┘
 Now playing: Article title / source              3 of 20   1.0x
 [Previous] [Play/Pause] [Next] [Stop]     00:15 ───●─── 00:32 [Volume]
```

Illustrative data/layout only. Actual categories and counts come from Miniflux. Phase 1 hides audio/translation controls until implemented; do not display fake working buttons or placeholders as real content. Proposed player is a fixed/sticky footer with content inset so it never hides an article. Mobile collapses sidebar into accessible drawer and player into compact strip with expandable controls.

## Visual system
- Background dark charcoal, surfaces slightly lighter; accent soft blue; text near white, secondary cool grey; red/amber reserved for meaningful errors/status. Proposed tokens: BG #14181e, surface #1d242d, primary #e5eaf0, secondary #aeb8c5, accent #8bbcf5, boundary #343b45.
- Reading column about 900–1080 px maximum; title ~22–24 px, semi-bold, line height 1.35; excerpt ~16 px, 1.6; Chinese fonts system fallbacks (Microsoft YaHei/PingFang SC/Noto Sans CJK); allow natural wrap with no clipping.
- Source/time compact text labels with adequate contrast. Prefer meaningful metadata; no decorative numbering. Dim secondary action icons; always provide accessible names and tooltips; touch hit areas at least 44px suggested.
- Use visible focus, semantic controls, predictable tab order, reduced-motion support. Active playing state uses label/icon plus color (not color alone).

## Interaction behavior
- Category/filter changes request first page, clear stale results and retain explicit selection. Search if supported, debounce with request cancellation. Previous result may remain with stale indicator on transient refresh failure.
- Entry list includes original title, safe extracted text excerpt, source, published date/time and optional read/star controls. Example excerpt cap 350 chars at logical word boundary (existing customization uses 350); consider sentences and CJK no-whitespace truncation. Full available sanitized content in detail view.
- Original link opens safely in new tab without opener. Mark read/unread is separate from opening external link; avoid surprise changes.
- State controls reflect success/failure, disable pending duplicate clicks and re-fetch authoritative value. Filters may remove a read entry from unread list; active playback must not jump.
- Future date display: show date or "scheduled/future", not negative "days ago".
- No translations in Phase 1 unless provided by an approved existing integration. TwinRead remains an optional separate extension, not part of required data flow.

## Player (Phase 2 onward)
- Per-entry play, play-all current scope (default loaded entries only, clearly labeled); no automatic pagination or unbounded synthesis by default.
- Snapshot ordered IDs/segments and selected mode when playing. Show queue count, source, active article/segment, elapsed/total of actual audio, pause/resume/previous/next/stop. Seek and playback rate only where audio supports them.
- Cancel stale fetch/generation on skip/stop/filter changes; use request generation IDs to ignore late completions. Changing filter keeps active queue unless user explicitly rebuilds it.
- On error, retain current item with retry/skip; no mark-as-read on failure. Stop at queue end; no implicit loop.
- Default auto-scroll optional; off during manual reading. Auto read disabled by default and executes only after all selected segments of an item finish successfully.
- Language selector (EN, 中文, EN+中文), title-only/title+excerpt, independent voices; when changing mode while active, explain whether to restart item. Proposed speed 0.75–2x via browser playbackRate.
- State badges distinguish generating, buffering, playing, paused, failed; cached audio reuses unchanged text. Respect browser user-gesture autoplay policies.
- Settings: timezone, preferences, list size, voice choices, cache usage and clear-cache confirmation later. Never show provider secrets or allow arbitrary upstream URLs in browser.
