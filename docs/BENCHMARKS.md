# Benchmarks

Tandem **4.3.0**, December 2026. Cloud orchestrator: **Opus 5.5** (`claude-opus-5-5`) in Claude Code. Local executor: Qwen4 35B A3B on Strata, text only (no vision). Earlier campaigns were removed from the repository and stay in the git history.

## Method

Each task is run as pairs in fresh workspaces:

- **Direct:** Opus does the work itself. No MCP server is loaded.
- **With Tandem:** the same request with the fixed suffix "Usa Tandem.", and the Tandem MCP server in the autonomous profile (`TANDEM_PROFILE=autonomous`, fresh `TANDEM_HOME` per attempt). Opus writes a contract and calls `delegate` once. The call blocks while the local model writes, runs the checks and repairs, with no cloud call. Opus gets back a one-line `ACCEPTED`, or only what still fails. On web work the receipt also carries the live 1280x800 screenshot as MCP image content.

Both arms run `claude -p --output-format json` with the same isolated setup: `--setting-sources ""` (no user settings, plugins or `CLAUDE.md`), `--strict-mcp-config`, slash commands disabled, permissions bypassed. The harness also strips the variables of the parent shell session (`CLAUDE*` except auth, `TANDEM_*`, `MCP_*`, `ANTHROPIC_*` except auth) and records the removed names, never the values. Each attempt works in `/tmp/tandem-bench/<run>/` and the workspace is copied back into the run folder afterwards.

**How the arms ran.** Run 1 (`20261210-222916_strata_qwen4`, started 2026-12-10 21:29 UTC, Claude Code 2.1.341, Tandem code = commit `f992d4c`) did 5 tasks x 3 counterbalanced pairs with both arms (30 attempts). Its 15 Direct attempts are the Direct arm of this report. Two Tandem jobs of run 1 got stuck on a Tandem bug (see below), so its Tandem attempts are kept in the run folder, marked `superseded`, and left out of the report. Run 2 (`20261211-030604_strata_qwen4_tandem`, started 2026-12-11 02:06 UTC, Claude Code 2.1.345, Tandem code = commit `e96956c`) ran the 15 Tandem attempts again, alone, on the fixed code. They are the Tandem arm of this report. The arms therefore ran hours apart, not interleaved, and with different CLI versions.

**Cloud cost** is `total_cost_usd` from the `result` event (list prices). Input, cache writes, cache reads and output tokens are recorded too. **Main metric:** cloud cost per successful result, with failed attempts counted in the cost:

    cost per success = cost of all attempts / successful attempts

An attempt **succeeds** when an independent evaluator, which neither arm sees, passes the artifact in all three repetitions of the re-evaluation and the attempt ended inside its budget. All 30 verdicts agreed across their three repetitions. The report was re-evaluated on 2026-12-11 at 03:35 UTC with nothing else running.

**Tasks** (`tasks.py`): `py_discount` (5-line bug fix, budget 15 min), `py_cron` (cron parser module with tests, 40 min), `web_boids` (boids web simulation, 40 min), `gen_orbital` (orbital web simulation, 40 min), `gen_portal_spec` (3D neon portal, one page or four files, 70 min). `gen_portal_spec` replaces `gen_portal`: its prompt states the control behaviour the evaluator checks (Pause freezes everything and becomes Play, Orbit OFF stops the camera and the grid floor, speed slider 0.2 to 3.0 starting at 1.0, Reset returns to running, Orbit ON, speed 1.0, soft glows with no large white areas). The old `gen_portal` was dropped because its evaluator checked behaviour the prompt did not ask for.

**The evaluators changed in 4.3.0** (portal controls found by label, null guards, a crash is a failing verdict) and the portal task is new, so these numbers are not comparable with earlier campaigns. Evaluator SHA-256 prefixes, from `REEVAL_STRATA.json`:

| Evaluator | SHA-256 prefix |
| --- | --- |
| `check_boids_behavioral.mjs` | `1f1a0c76` |
| `check_orbital_behavioral.mjs` | `26d1a1e5` |
| `check_portal_behavioral.mjs` | `022849b6` |
| `check_portal_visual.mjs` | `0b3be404` |
| `check_stars.mjs` | `bf35a6a7` |

The full hashes are in the report. The Tandem code of each run is copied before the first attempt and its SHA-256 is recorded (run 1 `b3347df4`, run 2 `06cd5ec3`).

Runner: [`run_pair.py`](../benchmarks/opus/run_pair.py) · Tasks and evaluators: [`tasks.py`](../benchmarks/opus/tasks.py) · Re-evaluation: [`reeval.py`](../benchmarks/opus/reeval.py) · Report: [`REEVAL_STRATA.json`](../benchmarks/opus/REEVAL_STRATA.json) · Sensitivity report: [`REEVAL_STRATA_FIRST_PASS.json`](../benchmarks/opus/REEVAL_STRATA_FIRST_PASS.json)

Interactive version, also on mobile: [alenoc.github.io/tandem-mcp](https://alenoc.github.io/tandem-mcp/) (built from [`site/`](../site) by `scripts/build_site.py`).

## Test machine and local model

All local work ran on one desktop PC; the local model ran entirely on the GPU.

| Part | Value |
| --- | --- |
| CPU | Intel Core i9-9900K, 8 cores, 16 threads, 3.6 GHz |
| GPU | AMD Radeon RX 6800 series (Navi 21), 16 GB VRAM |
| RAM | 22 GiB available to the system |
| OS | Ubuntu 26.04.1 LTS, Linux 7.0 |
| Model server | Strata 0.2.29 (control 0.1.77, HIP engine 0.1.76 for RX 6000) at `http://127.0.0.1:8080/v1` |

| Local model setting | Value |
| --- | --- |
| Model | `qwen4-35b-a3b-gsq-rco-iq3_xxs`: Qwen4 35B A3B, mixture of experts, about 3B active parameters per token |
| Quantization | GSQ-RCO IQ3_XXS trunk GGUF (40 blocks) plus a UD-Q6_K_XL part for the remaining weights |
| Experts | profile 40x256 with automatic expert cache |
| Context length | 262,144 tokens maximum, 32,768 tokens resident in VRAM (`--kv-resident 32768`, `--kv-grow`); Tandem uses the server's context (no `TANDEM_CONTEXT` override) |
| Prefill chunk | 4,096 |
| VRAM reserve | 512 MiB |
| KV cache | int8, conversation cache from 2,048 tokens |
| Speculative decoding | multi-token prediction head, 3 speculative tokens (`--spec 3`, min p 0.5) |
| Parallel sessions | 1 (one request at a time) |
| Input | text only (`/health` says `images: false`) |
| Sampling sent by Tandem | temperature 0.1 (0.7 for 2 replies after 3 identical repeated calls), up to 12,000 tokens per executor step (`TANDEM_REPLY_TOKENS`), native tool calls, prefix-stable prompt cache |
| Tandem limits and gates per job | `TANDEM_JOB_SECONDS` = task budget minus 5 minutes, `TANDEM_MAX_REPAIRS` 20, `TANDEM_MAX_STEPS` 160, `TANDEM_WEB_MIN_FPS` 40, `TANDEM_SLOW_CHECK_S` 30 |
| Visual review | `TANDEM_VISUAL_REVIEW=auto`, but skipped because the model is text-only; `TANDEM_RECEIPT_SCREENSHOT=1` (screenshot attached to the receipt) |

**Measured local throughput (run 2, Tandem ledger):** 150 model calls, 1,289,375 prompt tokens and 281,646 completion tokens (178,480 of them reasoning) in 4,094 s of model time. That is about 69 completion tokens/s including prompt reading; Strata reports about 90 to 107 tokens/s while writing. The largest prompt was 26,800 tokens, the median 7,340.

The cloud side was Opus 5.5 (`claude-opus-5-5`) in Claude Code 2.1.341 (run 1, Direct arm) and 2.1.345 (run 2, Tandem arm).

## Results (4.3.0)

Direct comes from run 1, With Tandem from run 2 (fixed code), 5 tasks x 3 pairs, 15 attempts per arm. Run 1 took about 1.6 hours (21:29 to 23:07 UTC), run 2 about 1.3 hours (02:06 to 03:26 UTC).

| Task | Budget | Direct: cost per success | Tandem: cost per success | Change |
| --- | ---: | --- | --- | ---: |
| 5-line bug fix (`py_discount`) | 15 min | $0.0629 · 3/3 · 7 s | $0.0895 · 3/3 · 26 s | **+42%** |
| Cron parser module with tests (`py_cron`) | 40 min | $0.2524 · 3/3 · 55 s | $0.1246 · 3/3 · 7.2 min | **-51%** |
| Boids web simulation (`web_boids`) | 40 min | $0.2269 · 3/3 · 48 s | $0.1316 · 3/3 · 2.7 min | **-42%** |
| Orbital web simulation (`gen_orbital`) | 40 min | $0.3225 · 3/3 · 71 s | $0.1365 · 3/3 · 2.9 min | **-58%** |
| 3D neon portal (`gen_portal_spec`) | 70 min | $0.5620 · 3/3 · 2.3 min | $0.2823 · 2/3 · 10 min | **-50%** |
| **All 15 attempts per arm** | | **$4.28 total · 15/15 · $0.285 per success** | **$2.01 total · 14/15 · $0.144 per success** | **-53% total, -50% per success** |

Each cell gives the cost per success, the successes inside the budget and the median time per attempt. Over all 15 attempts, the Direct arm took 16.7 min and the Tandem arm 79.1 min (about 4.7x).

| Cloud tokens, all 15 attempts | Direct | With Tandem | Change |
| --- | ---: | ---: | ---: |
| Output | 124,180 | 36,442 | **-71%** |
| Cache writes | 202,636 | 145,886 | -28% |
| Cache reads | 874,424 | 573,875 | -34% |
| Local model tokens (free) | 0 | 1,564,091 | |

Output tokens are the most expensive part of the cost, and Tandem moves most of them to the local model.

### Every attempt (5 tasks x 3 pairs x 2 arms)

Generated from `REEVAL_STRATA.json`. Verdict is the re-evaluation (three repetitions). Run 1 is the Direct arm, run 2 the Tandem arm. The `job_continue` count is the number of hints Opus sent to the local job.

| Task | Pair | Arm | Run | Verdict | Cloud cost | Time | Cloud output tokens | Local tokens | Local job | Opus `job_continue` |
| --- | ---: | --- | --- | --- | ---: | ---: | ---: | ---: | --- | ---: |
| 5-line fix | 1 | Direct | 1 | pass | $0.063 | 7 s | 641 | 0 | n/a | n/a |
| 5-line fix | 1 | Tandem | 2 | pass | $0.134 | 26 s | 444 | 7,954 | verified | 0 |
| 5-line fix | 2 | Direct | 1 | pass | $0.063 | 7 s | 645 | 0 | n/a | n/a |
| 5-line fix | 2 | Tandem | 2 | pass | $0.068 | 27 s | 530 | 7,971 | verified | 0 |
| 5-line fix | 3 | Direct | 1 | pass | $0.062 | 7 s | 590 | 0 | n/a | n/a |
| 5-line fix | 3 | Tandem | 2 | pass | $0.066 | 26 s | 477 | 10,587 | verified | 0 |
| Cron | 1 | Direct | 1 | pass | $0.252 | 55 s | 7,263 | 0 | n/a | n/a |
| Cron | 1 | Tandem | 2 | pass | $0.131 | 9.7 min | 2,797 | 271,753 | verified | 0 |
| Cron | 2 | Direct | 1 | pass | $0.245 | 55 s | 7,056 | 0 | n/a | n/a |
| Cron | 2 | Tandem | 2 | pass | $0.125 | 6.5 min | 2,538 | 127,471 | verified | 0 |
| Cron | 3 | Direct | 1 | pass | $0.260 | 60 s | 7,599 | 0 | n/a | n/a |
| Cron | 3 | Tandem | 2 | pass | $0.118 | 7.2 min | 2,336 | 192,823 | verified | 0 |
| Boids | 1 | Direct | 1 | pass | $0.240 | 53 s | 6,933 | 0 | n/a | n/a |
| Boids | 1 | Tandem | 2 | pass | $0.132 | 5.6 min | 2,426 | 45,459 | verified | 0 |
| Boids | 2 | Direct | 1 | pass | $0.221 | 48 s | 6,124 | 0 | n/a | n/a |
| Boids | 2 | Tandem | 2 | pass | $0.126 | 2.7 min | 2,159 | 25,249 | verified | 0 |
| Boids | 3 | Direct | 1 | pass | $0.219 | 47 s | 6,012 | 0 | n/a | n/a |
| Boids | 3 | Tandem | 2 | pass | $0.136 | 2.5 min | 2,514 | 23,877 | verified | 0 |
| Orbital | 1 | Direct | 1 | pass | $0.286 | 65 s | 8,654 | 0 | n/a | n/a |
| Orbital | 1 | Tandem | 2 | pass | $0.142 | 2.6 min | 2,713 | 27,728 | verified | 0 |
| Orbital | 2 | Direct | 1 | pass | $0.378 | 71 s | 9,482 | 0 | n/a | n/a |
| Orbital | 2 | Tandem | 2 | pass | $0.135 | 3.4 min | 2,379 | 58,920 | verified | 0 |
| Orbital | 3 | Direct | 1 | pass | $0.304 | 70 s | 9,327 | 0 | n/a | n/a |
| Orbital | 3 | Tandem | 2 | pass | $0.133 | 2.9 min | 2,326 | 54,491 | verified | 0 |
| Portal | 1 | Direct | 1 | pass | $0.534 | 2.2 min | 16,370 | 0 | n/a | n/a |
| Portal | 1 | Tandem | 2 | pass | $0.165 | 14 min | 3,458 | 250,129 | verified | 0 |
| Portal | 2 | Direct | 1 | pass | $0.517 | 2.3 min | 16,696 | 0 | n/a | n/a |
| Portal | 2 | Tandem | 2 | pass | $0.229 | 10 min | 5,599 | 206,580 | verified | 0 |
| Portal | 3 | Direct | 1 | pass | $0.635 | 3.0 min | 20,788 | 0 | n/a | n/a |
| Portal | 3 | Tandem | 2 | fail (`visual`) | $0.171 | 10 min | 3,746 | 253,099 | verified | 0 |

### Attempts that need a note

Every attempt is in the totals above; nothing was excluded from the report or re-run, except the superseded Tandem pass of run 1 described first.

- **Run 1 stuck jobs and the superseded Tandem pass.** Two Tandem jobs in run 1 (Boids pair 2, Orbital pair 2) got stuck on a Tandem bug: Opus wrote `tandem:ui_test` regions in pixels (`[0,0,1280,800]`) and Tandem read them as fractions of the view, so the pixel read ran out of memory and each check timed out. Opus then patched those two pages itself through Bash. The bug is fixed in 4.3.0 (commit `e96956c`). The 15 Tandem attempts of run 1 were kept, marked `superseded`, and replaced by run 2.
- **Sensitivity check with the first Tandem pass.** The first pass (run 1, counterbalanced, same CLI as Direct) was re-evaluated the same way, with the same evaluator hashes, into `REEVAL_STRATA_FIRST_PASS.json`: Tandem 14/15, $2.09 total, $0.149 per success, 38,889 cloud output tokens. Against the same Direct arm that is -48% per success and -51% total. Its only failure is Orbital pair 3 (`clickSpawnsBurst`, `pauseStopsTime`, `resetRestoresInitialState`). Two of its 14 successes (Boids pair 2, Orbital pair 2) were finished by Opus patching the page through Bash after the stuck job, and Portal pair 1 used one `job_continue` hint. The headline does not depend on which Tandem pass is used.
- **Run 2 was clean.** No `job_continue` hints, no stuck jobs and no Opus patches. Every Tandem job ended `verified` on the first `delegate` call, except Portal pair 2.
- **5-line fix, pair 1 (cold cache).** It was the first attempt of run 2 and cost $0.134 because the cloud prompt cache was cold after a pause: 14,923 cache-write and 28,368 cache-read tokens, against about 6,200 and 37,100 for pairs 2 and 3. Pairs 2 and 3 cost $0.068 and $0.066 against Direct's $0.063 average, about +7%.
- **Portal pair 2: refused contract.** Tandem refused the first contract because a `ui_test` step was written as `{"action": "wait", "ms": 800}`. Opus called `delegate` again and the job was verified. The 4.3.0 error message now shows the expected form.
- **Portal pair 3: the one failure.** The page fails the evaluator's `visual` check with 5,659 near-white pixels in its sample area against a limit of 4,500. The prompt only says "keep glows soft, with small bright cores and no large white areas". Its controls pass. Direct passed the same limit 3/3.
- **No foreign traffic on the model server.** The Strata request log shows 150 requests during run 2, exactly the 150 model calls in the Tandem ledgers. Run 1 shows 121 requests, exactly the 121 Tandem model calls.
- **Arms not interleaved.** Direct ran in run 1 and Tandem in run 2, hours apart and with Claude Code 2.1.341 and 2.1.345. Time of day, API load and CLI version can differ between the arms.

## Screenshots and visual review

The local model is text-only, so no local visual review ran: the `visual_review` field is empty for all 15 Tandem attempts. The screenshot on the receipt was on, so Opus got the 1280x800 screenshot on every web receipt. Opus sent no visual hints (`job_continue` count 0 in all 15 attempts).

## What the numbers mean

- **Small edits do not pay:** the 5-line fix cost `+42%` with Tandem (`$0.0895` against `$0.0629`). Most of that is the cold-cache first attempt; without it the cost is about +7%. The guide tells Opus to do edits under about 30 lines itself.
- **Medium and large work saves 42% to 58% per success.** Overall `-50%` per success (`$0.144` against `$0.285`) and `-53%` total spend, with `-71%` cloud output tokens.
- **Where Tandem lost:** the 5-line fix, and Portal pair 3, which passed every local check and its controls but fails the evaluator's `visual` check.
- **Success rate:** Direct 15/15, Tandem 14/15. With 3 pairs per task, a 1-success gap is not decisive.
- **Time:** all 15 Tandem attempts took 79.1 min against 16.7 min for Direct (about 4.7x), the trade-off of a local model on a consumer GPU.

## Quality

GIFs were rendered with `render_gifs.mjs` (6 s at 960x600, scaled down) for the first pair of the portal and the orbital task. Pair 1 was used for both, not picked for looks, and every attempt of both arms passed in pair 1.

- **Portal pair 1:** both pages draw every element the prompt asks for and run at 60 FPS. Direct draws solid dark faces with neon edges and filled crystals from a side angle. Tandem draws a neon wireframe with the two counter-rotating rings and the glowing core clearly visible, and the HUD in one line. The looks differ, the completeness is comparable.
- **Orbital pair 1:** both run at 60 FPS. Direct adds polish not asked for (titled HUD "ORBITAL SIM", labelled stats, a usage hint, glowing planets with comet-like trails). Tandem is plainer (compact HUD, flat planet dots, thin trails).
- **Overall:** Direct pages still have more visual polish. The Tandem pages do what the prompt asks.

The local model does only what the contract says. The guide therefore asks Opus to keep requested labels verbatim, write the contract in the user's language, and state palette, layout and finish for UI work.

### 3D neon portal

<table>
  <tr><th width="50%">Direct (pair 1)</th><th width="50%">With Tandem (pair 1)</th></tr>
  <tr>
    <td><img src="../benchmarks/opus/gifs/portal_direct.gif" width="100%" alt="3D portal written directly by Opus"></td>
    <td><img src="../benchmarks/opus/gifs/portal_tandem.gif" width="100%" alt="3D portal written by the local model through Tandem"></td>
  </tr>
  <tr>
    <td align="center">$0.534 cloud · 2.2 min · passed · 60 FPS</td>
    <td align="center">$0.165 cloud · 14 min · passed · 60 FPS</td>
  </tr>
</table>

### Orbital simulation

<table>
  <tr><th width="50%">Direct (pair 1)</th><th width="50%">With Tandem (pair 1)</th></tr>
  <tr>
    <td><img src="../benchmarks/opus/gifs/orbital_direct.gif" width="100%" alt="Orbital simulation written directly by Opus"></td>
    <td><img src="../benchmarks/opus/gifs/orbital_tandem.gif" width="100%" alt="Orbital simulation written by the local model through Tandem"></td>
  </tr>
  <tr>
    <td align="center">$0.286 cloud · 65 s · passed · 60 FPS</td>
    <td align="center">$0.142 cloud · 2.6 min · passed · 60 FPS</td>
  </tr>
</table>

## Open limits

- Small edits do not pay: the 5-line fix costs more with Tandem.
- Time: Tandem takes about 4.7x the wall time of Direct over the 15 attempts (79.1 min against 16.7 min).
- The local model is text-only, so there is no local visual review. Only Opus sees the screenshot on the receipt.
- Sample size: 3 pairs per task. A 1-success gap (15/15 against 14/15) is not decisive.
- The arms were not interleaved: Direct ran in run 1 and Tandem in run 2, hours apart and with different Claude Code versions.
- Visual polish remains stronger on the direct path.

## Reproduce

    cd benchmarks/opus
    ../../.venv/bin/python run_pair.py --pairs 3 --tag mytag
    ../../.venv/bin/python run_pair.py --pairs 3 --arms tandem --tag mytag_tandem
    ../../.venv/bin/python reeval.py REEVAL_X.json runs/<run_dir> [runs/<run_dir> ...]
    node render_gifs.mjs <workspace_dir> <out.gif> [<workspace_dir> <out.gif> ...]

The default tasks are `py_discount,py_cron,web_boids,gen_orbital,gen_portal_spec`; use `--tasks` to pick others. The GIFs play in real time: each frame keeps the time it covered on the page, so a page that renders slowly shows fewer frames, not faster motion.

`run_pair.py` needs the `claude` CLI logged in, Strata (or another OpenAI-compatible server) with the executor model loaded at `http://127.0.0.1:8080/v1`, Node and a Chromium build. The defaults can be overridden with `BENCH_LM_URL` and `BENCH_EXECUTOR`. With the Tandem arm selected, the runner stops unless the executor is listed by `GET <url>/models`. Run 1 took about 1.6 hours (21:29 to 23:07 UTC) and run 2 about 1.3 hours (02:06 to 03:26 UTC), mostly spent waiting for the local model.
