# Mandarin Voice Studio

## 3H.29 and 3H.30 · completed

The Reader integration shipped in `7e5c117` with standalone Mandarin Voice Studio **3H.30.10** on port 8882. MeloTTS-Chinese narrates each new Mandarin briefing. If synthesis fails, Studio retries the entire briefing once with Kokoro Yunyang. An explicit manual voice stays pinned. The content-based selector remains experimental and is off by default.

### Listening results

One listener reviewed the same 30 synthetic passages in two rounds. The first round recorded 29 preferences. Passage 26 was unrated. In 3H.29, A was Yunyang, B native Melo, C Melo with technical normalization and D Melo with an adapted dictionary. In 3H.30, both engines used a revised shared dictionary. The table counts first choices. Each category had five passages.

| Category | 3H.29 A / B / C / D | Tie / neither / unrated | 3H.30 Yunyang / Melo | Tie / neither |
|---|---:|---:|---:|---:|
| Mandarin | 1 / 0 / 0 / 0 | 4 / 0 / 0 | 0 / 2 | 3 / 0 |
| Brands | 3 / 1 / 0 / 0 | 1 / 0 / 0 | 1 / 3 | 1 / 0 |
| Acronyms | 1 / 0 / 0 / 2 | 0 / 2 / 0 | 1 / 1 | 2 / 1 |
| Technical products | 1 / 0 / 0 / 4 | 0 / 0 / 0 | 0 / 3 | 2 / 0 |
| Finance | 1 / 0 / 0 / 4 | 0 / 0 / 0 | 0 / 2 | 3 / 0 |
| Long passages | 2 / 0 / 1 / 1 | 0 / 0 / 1 | 1 / 4 | 0 / 0 |
| **Total** | **9 / 1 / 1 / 11** | **5 / 2 / 1** | **3 / 15** | **11 / 1** |

- **3H.29** produced 120 level-matched clips. Melo variants won 13 of 22 decisive votes (59.1%). Some variants used identical input, so individual wins cannot establish the effect of a particular rule.
- **3H.30** produced 90 new clips and retained 60 earlier controls. On the 18 decisive choices, always selecting Melo matched 15 (83.3%), automatic routing matched 10 (55.6%) and always selecting Yunyang matched 3 (16.7%). Including ties as acceptable gives 26, 21 and 14 out of 30 respectively. The automatic figure measures agreement with the preferred engine. The two rounds used different choices and dictionaries.
- **3H.30.8A–B** followed up on the one remaining rejection, sample 12. Samples 11 and 13 had moved from neither to tie. Across sample 12, API alone, GPU alone and a mixed briefing, English letter names won **4/4**. The review used 13 new clips and one original. Normalized speech uses `ay pee eye` for API and `gee pee you` for GPU, including GPU 使用率. Display text stays unchanged.

### Performance benchmarks

Each row covers 30 warm synthetic runs. Speed is total audio duration divided by total generation time. GPU runs used an RTX 5070. The native Melo CPU run used six threads on a Core Ultra 9 285K.

| Round and mode | Median ms | P95 ms | Speed |
|---|---:|---:|---:|
| 3H.29 A · Yunyang GPU | 85 | 270 | 74.1× |
| 3H.29 B · native Melo GPU | 146 | 357 | 44.1× |
| 3H.29 C · technical Melo GPU | 126 | 337 | 51.5× |
| 3H.29 D · dictionary Melo GPU | 128 | 348 | 51.8× |
| 3H.29 B · native Melo CPU | 1,435 | 3,934 | 4.3× |
| 3H.30 Yunyang GPU | 94 | 305 | 62.0× |
| 3H.30 Melo GPU | 149 | 371 | 45.7× |
| 3H.30 automatic GPU | 136 | 350 | 55.2× |

3H.29 Melo timing excluded WAV writes. Yunyang included worker communication and temporary file handling. 3H.30 measured the isolated Studio API through 24 kHz WAV delivery. Cold first calls took 4.75 s for Yunyang and 6.92 s for Melo. These measurements do not predict concurrent production latency.

### Verification and release checklist

- [x] **3H.29** Pass six mocked tests before inference, verify all 120 files over HTTP and check browser playback and rating persistence.
- [x] **3H.30.1–8B** Pass 47 mocked checks before the final routing comparison and 57 before the pronunciation follow-up. Exercise real Yunyang synthesis with a simulated Melo outage and verify the primary recovers.
- [x] **3H.30.9** Pass 65 Studio and 70 Reader tests before live read-only verification. Verify Qwen translation, English then Mandarin browser playback, cache hits, force regeneration in temporary storage and fallback on the dev library. All 402 entries retained their read and starred states (28 read, 12 starred). No title or excerpt contained standalone API or GPU, so sample 12 supplied that check.
- [x] **3H.30.10** Pass 65 staged Studio tests, 62 targeted Reader tests and 14 frontend tests. Activate 66 dictionary rules, verify the private bridge and generate a seven-second synthetic Mandarin briefing from the deployed container. Confirm the public bundle, both Git remotes, all four dependency checks and the five-minute deployment observation window.
- [x] Verify all 49 Studio recording hashes and the unchanged path, size and modification-time inventory of 3,031 VPS WAV files. English remains Alice UK. Existing audio changes only on explicit regeneration.

### Operation

Use **Audio settings → Mandarin → MeloTTS · Yunyang fallback**. The old format stored the same pair for default and explicitly selected Yunyang. Both resolve to Melo on upgrade. Select **Kokoro → zm_yunyang** and save once to pin Yunyang again. Other saved voices remain selectable. The previous Reader can read the legacy preference row on rollback.

The standalone Studio uses the local Melo environment and weights in the sibling `melotts-evaluation` directory. Keep those files and the loopback Studio listeners on 8880–8882 for the production bridge. The audition servers on 8900–8902 were temporary and have been stopped. To preview a dictionary draft on 8882 use **Preview with Melo · Yunyang fallback**. The older instructions below describe historical releases.

## Phase 3C · Mandarin Voice Studio acceptance

Phase 3C closed with owner approval after listening to Kokoro `zm_yunyang`. This is a development selection. The optional 40-pair comparison was not completed and no numerical listening score was assigned.

## Approved decisions

- Use Kokoro, `zm_yunyang` and synthesis speed 1.0× for Mandarin. Playback speed remains an independent preference.
- Keep the standalone Studio and both Qwen3-TTS CustomVoice checkpoints for future evaluation. Defer optimization work in 3C.7B.
- Use global provider and voice settings. Preserve existing recordings across preference changes. Replace only on explicit successful regeneration. Keep English and Mandarin recordings independent. These rules carry forward to Phase 3D.

## Operating the local installation

The service lives outside this repository in `A:\workspace\mandarin-tts-service`. Its README covers dependencies, rebuild and backup. Model weights, keys, WAV files, reviews and service code stay outside this Reader repository.

From that directory run `.\start.ps1` if stopped, then open [the Studio](http://127.0.0.1:8882/). Use the local key in `data/access.key`. For CPU mode stop the current instance and run `.\start.ps1 -Device cpu`. Refresh an existing tab to load updated preferences. Quick audition and continuous playback start with the first selected configuration. Blind A/B order is randomized independently. To change the selection, save the first and second voices in Voice selection & pronunciation. Restoring the previous selection leaves cached recordings intact.

## Synthetic benchmark results

Windows RTX 5070, PyTorch 2.8.0+cu128. RTF is synthesis time divided by audio duration. A value below 1 means faster than playback. Model loading is separate. Peak figures are PyTorch allocations for the measured runs.

| Provider and voice | Load (s) | Warm RTF | Peak MiB |
|---|---:|---:|---:|
| Kokoro zm_yunyang | Already loaded | 0.014, 0.014, 0.013 | 739 |
| Kokoro zf_xiaobei | 4.59 | 0.012, 0.012 | 757 |
| Qwen3-TTS 1.7B Serena BF16 | 7.27 | 1.689, 1.732 | 4,250 |
| Qwen3-TTS 0.6B Serena BF16 | 6.50 | 1.662, 1.614 | 2,358 |

For samples 1, 12 and 32, Yunyang took 125, 109 and 109 ms to produce 8.65, 7.65 and 8.12 seconds of speech. The aggregate RTF was 0.014. The other rows use sample 1 for cold startup and samples 12 and 32 for warm synthesis. Both Qwen sizes missed real-time generation. A separate Qwen 0.6B CPU smoke test took 35.75 seconds for 9.52 seconds of audio after a 5.55-second load.

## Verification and limits

- [x] Mocked API and browser checks preceded inference. The closure run passed 12 tests and the mocked Edge workflow, including the default audition and playlist selections, Space, ratings, narrow layout and queue advancement.
- [x] Verified 37 cached mono 24 kHz PCM16 WAVs. Local cache retrieval measured 3.27 ms median and 5.13 ms maximum. Both initial clips played, paused and resumed in Edge.
- [x] Saved and read back the selected voice through the local Studio. Review and generation records were unchanged.
- [x] Used synthetic text only. No Miniflux connection or Reader deployment.
- [ ] Future work includes sustained memory measurements, Linux verification and Phase 3D integration. The short trials do not establish long-run throughput.

## v3H.19 mixed-language narration

The [Studio patch](mandarin-studio-3H19.patch) targets the separate Mandarin Studio after the earlier English phoneme and dash changes. On a fresh matching installation, check with `git apply --check`, apply once in the Studio directory and restart Studio on port 8882. The authenticated health endpoint reports 3H.19. Reverse with `git apply -R` and restart to roll back the code. No Reader migration is required.

Kokoro silently clipped inputs above 510 phoneme characters. The worker now measures the mixed pronunciation, splits long text near punctuation or word boundaries and sends at most 480 phoneme characters per segment. Every segment must return the expected phonemes, token durations and waveform length at 600 samples per duration unit for this model. Recheck that ratio on model upgrades. The Reader Kokoro path accepts longer assembled WAVs while retaining input limits.

- [x] Passed 29 offline Studio tests before CUDA inference.
- [x] Generated 669 and 697 character mixed passages in 1.75 and 2.08 seconds warm, producing 96.675 and 117.65 seconds of audio.
- [x] Repaired nine of 53 active Mandarin clips from saved translations. The three reported examples went from 18.575 to 26.75 seconds, 17.55 to 24.35 seconds and 17.325 to 26.65 seconds in display order.
- [x] Verified all 176 original WAV checksums including 123 English clips. Archived the nine originals and original index locally before switching active entries. No live Miniflux requests.
- [x] Owner reviewed mixed-language playback and requested pronunciation trials. The truncation repair remains in use.

## Pronunciation benchmarks

Completed v3H.20 and v3H.21 on the local RTX 5070 using the same three saved technical excerpts. Each row covers three recordings. Generation excludes model loading and loudness matching. RTF is total generation time divided by total audio duration. Below 1 means faster than playback. Timings are small-sample measurements, not quality scores.

| Trial | Option | Configuration | Median generation (s) | RTF |
|---|---|---|---:|---:|
| 3H.20 | A | Yunyang | 0.500 | 0.026 |
| 3H.20 | B | 90% Yunyang + 10% Daniel | 0.421 | 0.016 |
| 3H.20 | C | 75% Yunyang + 25% Daniel | 0.453 | 0.018 |
| 3H.20 | D | 60% Yunyang + 40% Daniel | 0.437 | 0.016 |
| 3H.20 | E | 50% Yunyang + 50% Daniel | 0.438 | 0.017 |
| 3H.20 | F | Qwen 0.6B Uncle Fu | 72.891 | 1.732 |
| 3H.20 | G | Qwen 1.7B Uncle Fu | 61.609 | 2.017 |
| 3H.20 | H | Yunyang with expanded terms | 0.406 | 0.016 |
| 3H.21 | A | Yunyang | 0.438 | 0.017 |
| 3H.21 | B | Acronyms and technical numbers | 0.453 | 0.017 |
| 3H.21 | C | Mandarin phonetic approximations | 0.375 | 0.015 |
| 3H.21 | D | **Hybrid dictionary · selected** | 0.359 | 0.014 |

- [x] **3H.20** Verified all 24 audio responses. Switching male speakers in the earlier trial was distracting. Blending voices did not resolve English accuracy. The owner found Qwen’s pauses too dramatic for news and preferred Yunyang’s delivery. Qwen 1.7B generated shorter clips, explaining its lower median time despite a higher RTF.
- [x] **3H.21** Verified all 12 audio responses, matched levels within each article and exposed the pronunciation scripts. The owner chose D, combining Chinese technical terms, phonetic approximations and letter names. The 3H.20 and 3H.21 option letters refer to separate trials.
- [x] Activated only the Mandarin Studio update. Existing recordings require explicit regeneration to adopt new rules. No Miniflux requests or English voice changes were part of these trials.

## v3H.21 pronunciation dictionary

Open [Mandarin Studio](http://127.0.0.1:8882/), unlock with the local Studio key, then expand **Pronunciation dictionary · Option D & voice selection**.

1. Enter one case-sensitive rule per line, for example `AI = 人工智能`. The longest phrase wins. Replacements run once. Latin word boundaries protect longer identifiers.
2. Prefix a rule with `#` to disable it. Removing a line and saving removes the rule. Add missing Option D rules restores absent entries and keeps custom and disabled rules.
3. Enter a Mandarin sentence and press **Ctrl + Enter** or **Preview with Yunyang**. This uses the draft without saving or publishing a recording.
4. **Save and resume** applies the dictionary to future normalized Mandarin generation across Reader accounts. Regenerate an existing Mandarin recording explicitly to apply edits. English narration is independent.

The [Studio patch](mandarin-studio-3H21.patch) applies after v3H.19 in the separate Mandarin service. Back up source and preferences before applying, run the Studio tests and restart only the Mandarin service. Legacy preferences inherit the 25 defaults without overwriting custom or disabled rules. After saving, the stored dictionary is authoritative. To roll back, reverse the patch and restore the prior preferences entry if needed. Keep recordings and reviews in place.

Verification included 31 mocked tests, the mocked Edge workflow and exact script comparison against all three Option D auditions. Two warm GPU previews took 125 ms each in isolation. After activation on 8882 the short preview took 4.953 s cold and 47 ms warm. All 280 previously inventoried Studio and Reader WAV files retained their checksums.
