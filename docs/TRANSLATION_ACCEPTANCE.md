# Phase 3A translation evaluation and benchmarks

Phase 3A.1–3A.8 is complete. The standalone Translation Studio uses Qwen3-8B Q4_K_M for English to Simplified Chinese. Tencent HY-MT1.5-7B Q4_K_M remains an explicit alternative. The Studio never switches providers automatically. All inputs were synthetic. No Miniflux access, cloud inference, Reader integration or Mandarin playback was part of this evaluation.

## Human evaluation

The owner evaluated 100 headline and excerpt pairs with randomized A/B positions. Each vote refers to two specific stored versions. A preference is an explicit choice, independent of the weighted score. Both models exceeded the 4.2/5 average target. Qwen won 51 of 84 decisive votes (60.7%) and led on weighted score in seven categories. Tencent led in technology and general news. Five-item categories are particularly sensitive to individual ratings.

| Category | Pairs | Qwen /5 | Tencent /5 | Qwen wins | Tencent wins | Ties | Neither |
|---|---:|---:|---:|---:|---:|---:|---:|
| Technology | 20 | 4.5275 | 4.7875 | 6 | 11 | 3 | 0 |
| Business and finance | 20 | 4.8150 | 4.6675 | 13 | 4 | 3 | 0 |
| International | 15 | 4.9000 | 4.3967 | 10 | 5 | 0 | 0 |
| Science and medicine | 10 | 4.7650 | 4.5950 | 7 | 3 | 0 | 0 |
| Australia | 10 | 4.9400 | 4.8650 | 4 | 2 | 4 | 0 |
| General | 10 | 4.6250 | 4.9100 | 4 | 5 | 1 | 0 |
| Numbers, currencies and dates | 5 | 5.0000 | 4.9700 | 1 | 1 | 3 | 0 |
| Mixed language and terminology | 5 | 4.9400 | 4.6200 | 4 | 1 | 0 | 0 |
| Ambiguity and difficult expressions | 5 | 4.7900 | 3.9900 | 2 | 1 | 1 | 1 |
| **Total** | **100** | **4.7730** | **4.6665** | **51** | **33** | **15** | **1** |

| Criterion | Weight | Qwen /5 | Tencent /5 |
|---|---:|---:|---:|
| Meaning | 35% | 4.69 | 4.56 |
| Natural Chinese | 25% | 4.75 | 4.73 |
| Terminology | 15% | 4.71 | 4.54 |
| Numbers and names | 15% | 4.95 | 4.84 |
| Completeness | 10% | 4.95 | 4.81 |

Six Tencent excerpts contained stray JSON or Markdown fragments (33, 51, 53, 59, 93 and 95). Excluding those pairs brings the averages close together at 4.759 for Qwen and 4.765 for Tencent. Qwen still led preferences 45 to 33. The official totals above include every vote.

## Phase 3A.8 verification

Seventeen mocked backend tests and a mocked Firefox check passed before local inference. The fresh run used temporary SQLite storage, 100 short synthetic news pairs per provider, one model at a time, llama.cpp b13683 with CUDA on an RTX 5070. Timing covers accepted warm headline-plus-excerpt generation including validation and any retry. It excludes model loading and rejected requests.

| Provider | Accepted | Blocked | Median | p95 | Maximum |
|---|---:|---:|---:|---:|---:|
| Qwen3-8B | 100 | 0 | 261.5 ms | 335 ms | 364 ms |
| HY-MT1.5-7B | 94 | 6 | 264 ms | 346 ms | 739 ms |

Tencent recovered one result on retry. Samples 16, 33, 59, 64, 92 and 98 remained blocked after one stricter attempt. Phase 3A.6 separately measured approximately 3.1 s to load a model and a 1.65 ms median cached pair lookup over 100 local requests.

Firefox started cached synthetic English WAV playback in 3–43 ms over 16 trials, eight during each provider's inference window. All trials advanced playback. This measures browser startup from embedded audio. Reader requests, simultaneous Kokoro generation and Mandarin playback remain untested.

**Evidence limits.** The fresh outputs have no human ratings. Automated checks cover formatting, common reasoning markers, numeric values, currencies and glossary matches. They cannot establish zero factual errors. Sample 97 still had unclear council wording and sample 100 inferred a coach's loss. Keep these cases for contextual review.

## Local operation and preservation

The Studio source and data live separately in the sibling news-translation-service workspace. From that directory run `.\start.ps1` and open [Translation Studio](http://127.0.0.1:8881/). The private inference process uses loopback port 8883. Check the dashboard for 100 evaluated pairs and open sample 53 to inspect the historical warning. Stop with `.\stop.ps1`.

The preservation audit compared all 224 translation versions, 100 votes and two preference records against the pre-hardening backup. Every record matched. Historical warnings block the narration handoff while leaving the original text available for review. Regenerating creates a new version and retains the old vote with the prior version. A failed attempt leaves the cache unchanged. No Reader migration or rollback is required.
