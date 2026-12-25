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
