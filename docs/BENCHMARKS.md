# Benchmarks

Tandem **4.4.0**, December 2026 (py, cron and boids ran on the 4.3.0 code). Cloud orchestrator: **Opus 5.5** (`claude-opus-5-5`) in Claude Code. Local executor: Qwen4 35B A3B on Strata, text only for py, cron and boids, with vision for orbital and portal. Earlier campaigns were removed from the repository and stay in the git history.

## Method

Each task is run as pairs in fresh workspaces:

- **Direct:** Opus does the work itself. No MCP server is loaded.
- **With Tandem:** the same request with the fixed suffix "Usa Tandem.", and the Tandem MCP server in the autonomous profile (`TANDEM_PROFILE=autonomous`, fresh `TANDEM_HOME` per attempt). Opus writes a contract and calls `delegate` once. The call blocks while the local model writes, runs the checks and repairs, with no cloud call. Opus gets back a one-line `ACCEPTED`, or only what still fails. On web work the receipt also carries the live 1280x800 screenshot as MCP image content.

Both arms run `claude -p --output-format json` with the same isolated setup: `--setting-sources ""` (no user settings, plugins or `CLAUDE.md`), `--strict-mcp-config`, slash commands disabled, permissions bypassed. The harness also strips the variables of the parent shell session (`CLAUDE*` except auth, `TANDEM_*`, `MCP_*`, `ANTHROPIC_*` except auth) and records the removed names, never the values. Each attempt works in `/tmp/tandem-bench/<run>/` and the workspace is copied back into the run folder afterwards.

**How the arms ran.** The report combines three runs. Run 1 (`20261210-222916_strata_qwen4`, started 2026-12-10 21:29 UTC, Claude Code 2.1.341, Tandem code = commit `f992d4c`) did 5 tasks x 3 counterbalanced pairs with both arms (30 attempts). Its Direct attempts of `py_discount`, `py_cron` and `web_boids` are the Direct arm of those tasks. Two Tandem jobs of run 1 got stuck on a Tandem bug (see below), so its Tandem attempts are kept in the run folder, marked `superseded`, and left out of the report. Run 2 (`20261211-030604_strata_qwen4_tandem`, started 2026-12-11 02:06 UTC, Claude Code 2.1.345, Tandem code = commit `e96956c`, Tandem 4.3.0) ran the Tandem attempts again, alone, on the fixed code, with the local model text only and no local visual review. They are the Tandem arm of `py_discount`, `py_cron` and `web_boids`. Those three tasks therefore ran hours apart, not interleaved, and with different CLI versions.

Run 3 (`20261211-083753_strata_qwen4_vision`, 2026-12-11 07:37 to 09:08 UTC, Claude Code 2.1.345, Tandem 4.4.0 code at commit `68f2845`, code SHA-256 prefix `661881ea`) reran `gen_orbital` and `gen_portal_spec` with both arms: 2 tasks x 3 counterbalanced pairs x 2 arms = 12 attempts. It used the same Strata 0.2.29 build and settings as runs 1 and 2 plus `--vision`: the same Qwen4 model now accepts images (`/health` says `images: true`). There is no separate vision model: Tandem used the executor model itself for the local visual review. Both arms of orbital and portal come from run 3. The old orbital and portal results of runs 1 and 2 were removed from the repository (files deleted, records dropped from their `results.json` with a `removed_tasks` note); they stay in git history. The report is the 30 attempts of 5 tasks x 3 pairs x 2 arms.

**Cloud cost** is `total_cost_usd` from the `result` event (list prices). Input, cache writes, cache reads and output tokens are recorded too. **Main metric:** cloud cost per successful result, with failed attempts counted in the cost:

    cost per success = cost of all attempts / successful attempts

An attempt **succeeds** when an independent evaluator, which neither arm sees, passes the artifact in all three repetitions of the re-evaluation and the attempt ended inside its budget. All 30 verdicts agreed across their three repetitions. The report was re-evaluated on 2026-12-11 at 09:25 UTC.

**Tasks** (`tasks.py`): `py_discount` (5-line bug fix, budget 15 min), `py_cron` (cron parser module with tests, 40 min), `web_boids` (boids web simulation, 40 min), `gen_orbital` (orbital web simulation, 40 min), `gen_portal_spec` (3D neon portal, one page or four files, 70 min). `gen_portal_spec` replaces `gen_portal`: its prompt states the control behaviour the evaluator checks (Pause freezes everything and becomes Play, Orbit OFF stops the camera and the grid floor, speed slider 0.2 to 3.0 starting at 1.0, Reset returns to running, Orbit ON, speed 1.0, soft glows with no large white areas). The old `gen_portal` was dropped because its evaluator checked behaviour the prompt did not ask for.

**The evaluators changed in 4.3.0** (portal controls found by label, null guards, a crash is a failing verdict) and the portal task is new, so these numbers are not comparable with earlier campaigns. The evaluator hashes did not change for run 3. Evaluator SHA-256 prefixes, from `REEVAL_STRATA.json`:

| Evaluator | SHA-256 prefix |
| --- | --- |
| `check_boids_behavioral.mjs` | `1f1a0c76` |
| `check_orbital_behavioral.mjs` | `26d1a1e5` |
| `check_portal_behavioral.mjs` | `022849b6` |
| `check_portal_visual.mjs` | `0b3be404` |
| `check_stars.mjs` | `bf35a6a7` |

The full hashes are in the report. The Tandem code of each run is copied before the first attempt and its SHA-256 is recorded (run 1 `b3347df4`, run 2 `06cd5ec3`, run 3 `661881ea`).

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
| Input | text only in runs 1 and 2 (`/health` says `images: false`); images accepted in run 3 (`--vision`, `images: true`) |
| Sampling sent by Tandem | temperature 0.1 (0.7 for 2 replies after 3 identical repeated calls), up to 12,000 tokens per executor step (`TANDEM_REPLY_TOKENS`), native tool calls, prefix-stable prompt cache |
| Tandem limits and gates per job | `TANDEM_JOB_SECONDS` = task budget minus 5 minutes, `TANDEM_MAX_REPAIRS` 20, `TANDEM_MAX_STEPS` 160, `TANDEM_WEB_MIN_FPS` 40, `TANDEM_SLOW_CHECK_S` 30 |
| Visual review | `TANDEM_VISUAL_REVIEW=auto`: skipped for py, cron and boids (runs 1 and 2, text-only model), on for orbital and portal in run 3 (up to 3 repair rounds, review reply budget 4,096 tokens); `TANDEM_RECEIPT_SCREENSHOT=1` (screenshot attached to the receipt) |

**Measured local throughput (run 2, Tandem ledger, measured on all five tasks before the orbital and portal records were removed):** 150 model calls, 1,289,375 prompt tokens and 281,646 completion tokens (178,480 of them reasoning) in 4,094 s of model time. That is about 69 completion tokens/s including prompt reading; Strata reports about 90 to 107 tokens/s while writing. The largest prompt was 26,800 tokens, the median 7,340.

The cloud side was Opus 5.5 (`claude-opus-5-5`) in Claude Code 2.1.341 (run 1, Direct arm of py, cron and boids) and 2.1.345 (runs 2 and 3).

## Results (4.4.0)

5 tasks x 3 pairs, 15 attempts per arm. `py_discount`, `py_cron` and `web_boids`: Direct from run 1, With Tandem from run 2 (Tandem 4.3.0, text only). `gen_orbital` and `gen_portal_spec`: both arms from run 3 (Tandem 4.4.0, with vision and the local visual review). Run 1 took about 1.6 hours (21:29 to 23:07 UTC), run 2 about 1.3 hours (02:06 to 03:26 UTC), run 3 about 1.5 hours (07:37 to 09:08 UTC).

| Task | Budget | Direct: cost per success | Tandem: cost per success | Change |
| --- | ---: | --- | --- | ---: |
| 5-line bug fix (`py_discount`) | 15 min | $0.0629 · 3/3 · 7 s | $0.0895 · 3/3 · 26 s | **+42%** |
| Cron parser module with tests (`py_cron`) | 40 min | $0.2524 · 3/3 · 55 s | $0.1246 · 3/3 · 7.2 min | **-51%** |
| Boids web simulation (`web_boids`) | 40 min | $0.2269 · 3/3 · 48 s | $0.1316 · 3/3 · 2.7 min | **-42%** |
| Orbital web simulation (`gen_orbital`) | 40 min | $0.4591 · 2/3 · 70 s | $0.1564 · 3/3 · 10.8 min | **-66%** (-49% on total spend: Direct lost one attempt) |
| 3D neon portal (`gen_portal_spec`) | 70 min | $0.4973 · 3/3 · 1.9 min | $0.1791 · 3/3 · 18 min | **-64%** |
| **All 15 attempts per arm** | | **$4.04 total · 14/15 · $0.288 per success** | **$2.04 total · 15/15 · $0.136 per success** | **-49% total, -53% per success** |

Each cell gives the cost per success, the successes inside the budget and the median time per attempt. The totals per task are: orbital Direct $0.9181 and Tandem $0.4691, portal Direct $1.4918 and Tandem $0.5373. Over all 15 attempts, the Direct arm took 15 min and the Tandem arm 114 min (about 7.6x).

| Cloud tokens, all 15 attempts | Direct | With Tandem | Change |
| --- | ---: | ---: | ---: |
| Output | 116,709 | 36,032 | **-69%** |
| Cache writes | 189,535 | 149,481 | -21% |
| Cache reads | 926,989 | 633,178 | -32% |
| Local model tokens (free) | 0 | 2,891,718 | |

Output tokens are the most expensive part of the cost, and Tandem moves most of them to the local model.

### Every attempt (5 tasks x 3 pairs x 2 arms)

Generated from `REEVAL_STRATA.json`. Verdict is the re-evaluation (three repetitions). For the 5-line fix, cron and boids, run 1 is the Direct arm and run 2 the Tandem arm; for orbital and portal both arms come from run 3, where the pair order alternated (Direct first in pairs 1 and 3, Tandem first in pair 2). The `job_continue` count is the number of hints Opus sent to the local job. "Local job" is the state of the last local job at the end of the attempt; `blocked` means the local model reported a check it could not pass with honest code.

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
| Orbital | 1 | Direct | 3 | fail (`trailsToggle`) | $0.302 | 69 s | 9,202 | 0 | n/a | n/a |
| Orbital | 1 | Tandem | 3 | pass | $0.168 | 5.4 min | 3,116 | 48,356 | blocked | 0 |
| Orbital | 2 | Direct | 3 | pass | $0.314 | 72 s | 9,614 | 0 | n/a | n/a |
| Orbital | 2 | Tandem | 3 | pass | $0.140 | 12 min | 2,575 | 259,217 | verified | 0 |
| Orbital | 3 | Direct | 3 | pass | $0.302 | 70 s | 9,194 | 0 | n/a | n/a |
| Orbital | 3 | Tandem | 3 | pass | $0.161 | 11 min | 2,755 | 366,135 | verified | 1 |
| Portal | 1 | Direct | 3 | pass | $0.457 | 1.9 min | 13,750 | 0 | n/a | n/a |
| Portal | 1 | Tandem | 3 | pass | $0.153 | 19 min | 3,052 | 572,098 | verified | 0 |
| Portal | 2 | Direct | 3 | pass | $0.429 | 1.8 min | 13,804 | 0 | n/a | n/a |
| Portal | 2 | Tandem | 3 | pass | $0.190 | 18 min | 4,393 | 442,254 | verified | 0 |
| Portal | 3 | Direct | 3 | pass | $0.605 | 2.5 min | 18,282 | 0 | n/a | n/a |
| Portal | 3 | Tandem | 3 | pass | $0.193 | 14 min | 3,920 | 490,514 | verified | 1 |

### Attempts that need a note

Every attempt is in the totals above; nothing was excluded from the report or re-run, except the superseded Tandem pass of run 1 described first.

- **Run 1 stuck jobs and the superseded Tandem pass.** Two Tandem jobs in run 1 got stuck on a Tandem bug: Opus wrote `tandem:ui_test` regions in pixels (`[0,0,1280,800]`) and Tandem read them as fractions of the view, so the pixel read ran out of memory and each check timed out. Opus then patched those pages itself through Bash. The bug is fixed in 4.3.0 (commit `e96956c`). The 15 Tandem attempts of run 1 were kept, marked `superseded`, and replaced by run 2 for py, cron and boids.
- **Sensitivity check with the first Tandem pass.** The first pass (run 1, counterbalanced, same CLI as Direct) was re-evaluated the same way, with the same evaluator hashes, into `REEVAL_STRATA_FIRST_PASS.json`. It now covers only the three tasks that remain in run 1 (py, cron, boids): Tandem 9/9 at $0.117 per success against Direct $0.181 (-35%). The headline Tandem arm on the same three tasks gives -36%. Boids pair 2 of that pass ended with Opus patching the page after the local job got stuck on the `ui_test` region bug (fixed in 4.3.0).
- **Runs 1 and 2 (py, cron, boids) were clean in the headline arms.** No `job_continue` hints, no stuck jobs and no Opus patches. Every Tandem job ended `verified` on the first `delegate` call.
- **5-line fix, pair 1 (cold cache).** It was the first attempt of run 2 and cost $0.134 because the cloud prompt cache was cold after a pause: 14,923 cache-write and 28,368 cache-read tokens, against about 6,200 and 37,100 for pairs 2 and 3. Pairs 2 and 3 cost $0.068 and $0.066 against Direct's $0.063 average, about +7%.
- **Direct orbital pair 1: the one failure.** The page fails `trailsToggle` in all three repetitions: turning trails off changed only 11 sampled pixels, and the evaluator wants at least 15. It is the Direct miss that makes the orbital Direct cost per success $0.4591 (2/3).
- **Tandem orbital pair 1: blocked.** The job ended `blocked` before any visual review. Opus wrote a `tandem:ui_test` step that clicked the canvas at `[900, 600]`, which `ui_test` did not support at that point (the step failed with a selector error). The local model did not fake the check: it reported it as one honest code cannot pass. Opus read the click handler with two read-only Bash calls (grep, sed), made no edits, and told the user the canvas click was not verified. The evaluator passed the page. Clicks on a point were added to `ui_test` after the run.
- **Tandem orbital pair 3 and portal pair 3: one `job_continue` each.** Opus sent each of them because of the visual-review note in the `ACCEPTED` receipt. That note quoted the last review although the executor had already changed the page after it. After the run, the receipt was changed to report how many local rounds of fixes were applied.
- **Strata 502 repeats.** 22 visual review requests went to Strata, 7 of them repeats: Strata refuses a structured reply cut by the output budget with HTTP 502, and Tandem repeated it with the same budget. After the run, a repeat gets a larger budget and the review budget is 4,096 tokens.
- **Three fixes landed after run 3** (Strata 502 budget, clicks on a point, receipt note). The benchmark did not run with them.
- **No foreign traffic on the model server.** The Strata request log shows 149 requests during run 3: the 142 completed local calls in the Tandem ledgers plus the 7 requests Strata refused with HTTP 502.
- **Arms not interleaved for py, cron and boids.** Direct ran in run 1 and Tandem in run 2, hours apart and with Claude Code 2.1.341 and 2.1.345. Time of day, API load and CLI version can differ between these arms. Orbital and portal ran as counterbalanced pairs in one run.

## Screenshots and visual review

For py, cron and boids the local model was text-only, so no local visual review ran. For orbital and portal (run 3) the same Qwen4 model accepted images. After the checks pass, the local model looks at the live 1280x800 screenshot as a front-end designer (defects plus finish) and sends fixes back. The checks and the 40 FPS floor run again after every round, so a fix cannot break the page. The screenshot is also attached to every web receipt, so Opus sees it as before.

- **Rounds:** 5 of the 6 Tandem jobs ran all 3 rounds. The reviewer never passed a page: it always asks for more finish, which costs local time only. Median 29 s per review (26 to 106 s).
- **What it found:** real defects that the checks and the evaluator do not see, for example a button label wrapping onto two lines, a crystal drawn as a square with a stray diagonal, a dark triangle inside the portal core, moons too small to see, a default browser slider clashing with the dark theme, and a HUD without hierarchy.
- **What it got wrong:** false claims, for example moons "not visible" when the screenshot shows them, and the required Particles readout called "unused". The executor checks each item against the contract and skips wrong ones.
- **Tandem orbital pair 1** ended `blocked` before any review (see the notes above), so it shows no review rounds.
- **Opus hints:** `job_continue` count is 1 on orbital pair 3 and portal pair 3 (stale receipt note), 0 in the other Tandem attempts.

## What the numbers mean

- **Small edits do not pay:** the 5-line fix cost `+42%` with Tandem (`$0.0895` against `$0.0629`). Most of that is the cold-cache first attempt; without it the cost is about +7%. The guide tells Opus to do edits under about 30 lines itself.
- **Medium and large work saves 42% to 66% per success.** Overall `-53%` per success (`$0.136` against `$0.288`) and `-49%` total spend, with `-69%` cloud output tokens. The orbital -66% is per success: on total spend it is -49%, because Direct lost one attempt.
- **Where Tandem lost:** the 5-line fix, and time: 114 min against 15 min.
- **Success rate:** Direct 14/15, Tandem 15/15. With 3 pairs per task, a 1-success gap is not decisive.
- **Time:** all 15 Tandem attempts took 114 min against 15 min for Direct (about 7.6x), the trade-off of a local model on a consumer GPU; the local visual review adds to it on orbital and portal.

## Quality

GIFs were rendered with `render_gifs.mjs` (6 s at 960x600, scaled down) for pair 1 of run 3, for the portal and the orbital task. Pair 1 was used for both, not picked for looks.

- **Orbital pair 1:** Direct is richer: planets with rings, moons and glows, a titled HUD with labelled stats and a usage hint. This Direct attempt fails the evaluator's trails toggle check. Tandem pair 1 is the attempt that ended `blocked` before any visual review, so it shows no review rounds: titled HUD with labelled stats, a large glowing star, plain planets with trails. The Tandem screenshots of pairs 2 and 3 (three review rounds each, in `runs/20261211-083753_strata_qwen4_vision/screenshots/`) show a sectioned HUD, a themed slider, glowing planets and visible moons.
- **Portal pair 1:** both draw every element the prompt asks for and show 60 FPS. Direct: a subtler neon wireframe with glow and back-face culling (POLYS 40/84), the portal ring with a crystal in it. Tandem: bolder, filled translucent faces, a cyan and magenta grid, particles inside the ring and a bright core. Different looks, comparable richness.
- **Overall:** Direct is still richer on orbital pair 1. On the portal the two are comparable.

The local model does only what the contract says. The guide therefore asks Opus to keep requested labels verbatim, write the contract in the user's language, and state palette, layout and finish for UI work.

### 3D neon portal

<table>
  <tr><th width="50%">Direct (pair 1)</th><th width="50%">With Tandem (pair 1)</th></tr>
  <tr>
    <td><img src="../benchmarks/opus/gifs/portal_direct.gif" width="100%" alt="3D portal written directly by Opus"></td>
    <td><img src="../benchmarks/opus/gifs/portal_tandem.gif" width="100%" alt="3D portal written by the local model through Tandem"></td>
  </tr>
  <tr>
    <td align="center">$0.457 cloud · 1.9 min · passed · 60 FPS</td>
    <td align="center">$0.153 cloud · 19 min · passed · 60 FPS</td>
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
    <td align="center">$0.302 cloud · 69 s · failed (trails toggle)</td>
    <td align="center">$0.168 cloud · 5.4 min · passed (job blocked, no review)</td>
  </tr>
</table>

## Open limits

- Small edits do not pay: the 5-line fix costs more with Tandem.
- Time: Tandem takes about 7.6x the wall time of Direct over the 15 attempts (114 min against 15 min).
- Three fixes landed after run 3 (Strata 502 budget, clicks on a point in `ui_test`, receipt note), so the benchmark did not run with the released code. The local visual review never passed a page and made some false claims.
- Sample size: 3 pairs per task. A 1-success gap (14/15 against 15/15) is not decisive.
- Two Tandem code versions: py, cron and boids ran on 4.3.0 text only, orbital and portal on 4.4.0 with vision. For py, cron and boids the arms were not interleaved: Direct ran in run 1 and Tandem in run 2, hours apart and with different Claude Code versions.
- Direct is still richer on orbital pair 1.

## Reproduce

    cd benchmarks/opus
    ../../.venv/bin/python run_pair.py --pairs 3 --tag mytag
    ../../.venv/bin/python run_pair.py --pairs 3 --arms tandem --tag mytag_tandem
    ../../.venv/bin/python reeval.py REEVAL_X.json runs/<run_dir> [runs/<run_dir> ...]
    node render_gifs.mjs <workspace_dir> <out.gif> [<workspace_dir> <out.gif> ...]

The default tasks are `py_discount,py_cron,web_boids,gen_orbital,gen_portal_spec`; use `--tasks` to pick others. The GIFs play in real time: each frame keeps the time it covered on the page, so a page that renders slowly shows fewer frames, not faster motion.

`run_pair.py` needs the `claude` CLI logged in, Strata (or another OpenAI-compatible server) with the executor model loaded at `http://127.0.0.1:8080/v1`, Node and a Chromium build. The defaults can be overridden with `BENCH_LM_URL` and `BENCH_EXECUTOR`. With the Tandem arm selected, the runner stops unless the executor is listed by `GET <url>/models`. Run 1 took about 1.6 hours (21:29 to 23:07 UTC), run 2 about 1.3 hours (02:06 to 03:26 UTC) and run 3 about 1.5 hours (07:37 to 09:08 UTC), mostly spent waiting for the local model. Run 3 needs Strata started with `--vision`.
