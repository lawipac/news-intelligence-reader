# Phase 3C · Mandarin Voice Studio acceptance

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
