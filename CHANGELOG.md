# Changelog

## 4.4.2

### Slow checks fail fast
- **`check_seconds`:** each verify command could run at most 900 s, a fixed limit. A check that needs longer (in a real job a full route and DRC gate of about 1000 s) timed out at every verification, so the job could never pass and sat for 15 minutes on each try. `delegate` (full and autonomous profiles) now takes `check_seconds`, the limit of each verify command; the default comes from `TANDEM_CHECK_TIMEOUT` (900) and it never exceeds `max_seconds`. It is kept with the job, so `job_continue` uses it too.
- **A check that times out before the work refuses the contract:** when a check does not finish within its limit in the baseline run, the job stops there with `contract refused before any work`, names the check and asks for `check_seconds` with the real duration or a faster check. Before, the executor started work that no verification could ever accept.
- **No run() of a check that can only time out:** the executor used to run the slow check itself with `run()`, whose limit is 180 s (`TANDEM_RUN_TIMEOUT`), and waited three minutes for a sure timeout. A verify command that took longer than that limit before the work is now refused at once, with the advice to call finish so the server runs it with the check limit.

### Contract
- **allow_run patterns with `&&` or `;` are refused:** commands are matched one part at a time, split at `&&`, `||`, `;` and `|`, so a pattern such as `'^cd scripts && '` never matched and every `run()` of the executor was refused (four wasted steps in the same job). `delegate` now refuses such a pattern and shows the form that works: one pattern per part, for example `'^cd scripts$'` and `'^python3 '`. Escaped characters and character classes (`\;`, `[^;]`) are not counted.

## 4.4.1

### Checks
- **Check scripts outside the project:** the jail that runs `verify_commands` shows only the workspace and the system folders, with `$HOME` and `/tmp` empty, so a check script kept outside the project (for example `~/checks/check.mjs` or `/tmp/check.sh`) was missing there and the job ended `FAILED` although the code was complete. A file that a check names by an absolute or `~` path outside the workspace is now mounted read only at the same path; the rest of `$HOME` stays hidden. Only the file is mounted, not its folder: a script that imports files next to it should live in the workspace.

## 4.4.0

### Local visual review
- **Defects plus finish:** the local review now acts as a front-end designer: besides defects (blank canvas, broken geometry, stray lines, overlaps, unreadable text, missing controls) it asks for the finish a careful developer would ship (titles and labels, hierarchy, spacing, depth and glow, an empty or flat scene). Every fix must keep the contract constraints and the frame rate, and a value that is correct for the state shown is not reported.
- **The executor checks each item:** the repair message lists the fixes and finishing touches, and tells the executor to check each against the code and the contract and to skip any that is wrong or conflicts with the contract.
- **No stale critique in the receipt:** an accepted job whose last visual review failed used to quote that review to the orchestrator, although the executor had already changed the page after it. In the benchmark run Opus took two such notes for open defects and spent a `job_continue` on each. The receipt now says how many local rounds of fixes were applied, and the attached screenshot shows the final page.
- **More rounds, bigger reply:** `TANDEM_MAX_VISUAL_REPAIRS` defaults to 3 (cap 5 unchanged) and the review reply budget is 4096 tokens; each issue or fix keeps up to 400 characters (200 before), so a concrete fix is not cut in half. The review still never blocks acceptance.

### Any graphic output, not only web pages
- **`preview_images`:** `delegate` (full and autonomous profiles) takes up to 3 workspace paths of images that a verify command renders, for any graphic output: a 3D model (for example `xvfb-run openscad -o preview.png model.scad`), a generated image, a chart or a desktop interface. After each check round Tandem copies the renders into the job folder, the local visual review judges them with a prompt for a designer instead of a front-end developer, and the receipt attaches them. A render that is missing, empty or older than the check round is named in the receipt and never judged. Web pages keep the same capture and prompt as before. In a local test the executor wrote an OpenSCAD pen holder, the review asked for a rounded rim and noted that the renders did not show the bottom holes, so the contract should render views that show every required part.

### Polish from the orchestrator
- **One hint on the look:** an accepted receipt with attached images asks the orchestrator to judge the output as it would ship it and, when the subject is hard to read, cluttered or misaligned, or text and values look unfinished, to call `job_continue` once with at most 3 short lines of exact fixes. The cost is the image it already received and a short hint.
- **A failed polish keeps the accepted version:** before a hint goes on with an accepted job, Tandem saves the accepted files, screenshot and previews. If the polish round does not end verified, they are put back, the job stays accepted and the receipt says the hint failed, so a polish can never turn a pass into a failure. `job_rollback` still undoes the whole job.

### Local model calls
- **A cut reply gets a larger budget on Strata too:** Strata refuses a structured reply that runs out of the output budget with HTTP 502 (`finish_reason=length`). Tandem took it for a short outage and asked again up to three times with the same budget, which was cut again. It now asks once more with a larger budget, as it already did for a plain reply cut off by the budget. In the benchmark run 7 of the 22 visual review requests were such repeats.

### UI tests
- **Click on a point:** a `tandem:ui_test` click step takes a point `[x, y]` of the view (fractions 0-1 or pixels) besides a selector, and sends real mouse events there, so `pointerdown` and `click` listeners of a canvas fire. A malformed click target is refused when the contract is written. In the benchmark the orchestrator wrote such a step for a canvas click and the local model reported the check as one honest code cannot pass.

### Honest checks
- **No faked results:** the executor is told to make checks pass with code that works for a real user, never by redefining native properties or browser APIs, special-casing the test input or hard-coding an expected value, and to call finish with `blocked` when a check cannot pass with honest code. In a test run the local model had overridden a range input's `value` so that a check expecting the string `"1.0"` passed, which left the slider dead for a real user.
- **Numbers as numbers:** the autonomous guide asks the orchestrator to compare numbers as numbers in `tandem:ui_test` steps (a range input set to 1.0 reads `"1"`).
- `tests/test_agent_fixes.py` now exits with an error when a check fails, so CI sees it.

### Benchmark
- **Orbital and portal on the released code:** both arms of the orbital and portal tasks ran on the released Tandem 4.4.0 (commit `b4fa99b`, with the polish hint and the three fixes) with Strata started with `--vision`. Two earlier orbital and portal runs on 4.4.0 code were removed from the repository (the committed one stays in git history). Py discount, cron and boids are unchanged from 4.3.0 (text only). Run `20261211-154354_strata_qwen4_polish`.
- **Headline (5 tasks, 15 attempts per arm):** Direct 15/15 at `$0.302` per success, Tandem 14/15 at `$0.144`: -52% per success, -55% total spend, -73% cloud output tokens. Orbital -31% per success (-54% total), portal -72%. Tandem takes 128 min against 18 min.
- **The Tandem miss:** orbital pair 1. Its HUD refreshes 4 times a second and the evaluator reads it 80 to 150 ms after a click, so on a busy machine it reads a stale time and particle count; the page passes when checked alone. The same evaluator failed one of three repetitions of a Direct page in an earlier check of this run.
- **Visual review and polish:** the local review passed one page and ran three rounds on four. Opus sent one polish hint in five accepted jobs (portal pair 2, about `$0.04`). In a blind side by side the Tandem portals are bolder and seen from the front; Direct orbital pages carry more polish.

## 4.3.0

### Strata support
- **Strata is recognised:** a server whose `/health` answers `"service": "strata"` is typed `strata` and labelled Strata. It also answers `/props` like llama.cpp and was reported as llama.cpp before. The model list, the loaded state, the context length and whether the model takes images come from its `/v1/models` rows.
- **Auto-detection prefers a loaded model:** with no `TANDEM_BASE_URL`, when several local servers answer, Tandem takes the first one that reports a loaded chat model, then the first that cannot tell, then the first that answers. An idle Ollama on `11434` no longer wins over a server on `8080` with its model loaded.
- **Status:** `executor_status` labels each answering server by what it is, not by its port, and no longer lists the active server again among the others.

### Fixes from a code review
- **Local loop:** rollback restores the pre-task bytes of a file that a command changed before the executor edited it; `write_file` writes a JSON object or array as JSON and refuses `null` instead of writing Python text; a write that cannot be encoded no longer empties the file; a reply of a thinking model with reasoning and no answer is handled like a silent reply (nudge, then `stuck`) instead of ending the job in `error`; compacted dotfiles keep their name; a search pattern with a newline no longer crashes the `rg` path; the reply budget leaves room for the tool schemas; a finish that arrives with no time left ends `out_of_time` instead of running the checks for one second.
- **Receipts and jobs:** a job sent on with `job_continue` no longer keeps the acceptance of an earlier round, so a failed continuation is never reported as accepted; a stop flag left by a host timeout no longer stops the next `job_continue` at once; an unknown job id answers `unknown job` instead of a failed receipt; the host watcher stops at once on a job that does not exist; a regression check that hangs is killed with its process group and recorded as failed.
- **Sandbox:** denied commands are found after shell operators, redirections, keywords, assignments, quotes and `$IFS`; a redirection target is unquoted the way the shell reads it before the protected-file check; the process group of a command is killed when it ends, so background children do not outlive it; secret masking also covers `export NAME=...`, assignments in the middle of a line and quoted JSON or YAML keys.
- **Web checks:** a page that blocks the main thread fails as unresponsive instead of `not_evaluated`, and Chromium and its temp folder are always cleaned up; same-origin resources that fail to load or answer HTTP 400 or more are reported like script errors; `tandem:ui_test` key steps send key codes and text, so `keyCode` and `e.key` handlers work; the probe servers decode URL paths; a `tandem:ui_test` `region` given in pixels of the 1280x800 view (for example `[0,0,1280,800]`) is read as pixels instead of as fractions, which made the pixel read run out of memory and left the job stuck, and a region that is neither is refused with a clear message. A `tandem:ui_test` step written as `{"action": "wait"}` is refused with the form Tandem expects (`{"wait": 500}`), so the orchestrator can fix the contract in one call.
- **Visual review:** a model known to be text-only is never sent a screenshot; a timeout or a model id that contains `vision` no longer marks a vision model as text-only.
- **Settings:** a bad numeric value in a `TANDEM_*` storage setting falls back to its default instead of stopping the server.

### Tests and benchmarks
- New `tests/test_strata.py`, `tests/test_agent_fixes.py` and `tests/test_sandbox_web_fixes.py`, all run by CI. CI now also runs `test_compaction`, `test_e2e_receipt`, `test_host_runner`, `test_not_evaluated`, `test_compact_receipt`, `test_web_check` and `test_router`, which passed but were not run.
- The earlier benchmark runs, reports, GIFs and the first benchmark suite are removed. `benchmarks/opus/run_pair.py` now defaults to Strata and `qwen4-35b-a3b-gsq-rco-iq3_xxs`, checks before the start that the model is loaded, runs each attempt in a workspace outside the repository, no longer passes the session variables of the shell that launched it to the orchestrator CLI, records infrastructure errors apart, and takes `--context` and `--effort`. The portal task is now `gen_portal_spec`, whose prompt states the control behaviour the evaluator checks.
- New campaign with Opus 5.5 and `qwen4-35b-a3b-gsq-rco-iq3_xxs` on Strata (report `benchmarks/opus/REEVAL_STRATA.json`, details in `docs/BENCHMARKS.md`): Direct 15/15, Tandem 14/15; Tandem cut total cloud spend by 53% and cloud cost per success by 50% (`$0.144` against `$0.285`), with 71% fewer cloud output tokens. The 5-line fix still costs more with Tandem. The first Tandem pass, superseded after the `ui_test` region fix, gave 14/15 at `$0.149` per success (`REEVAL_STRATA_FIRST_PASS.json`). The architecture PDFs, the README and the benchmark site show the new numbers.

## 4.2.0

### Visual review without cloud code generation
- **Live 1280x800 screenshot capture:** `tandem:web_check` (`tandem_mcp/_web_probe.mjs`, `tandem_mcp/web_check.py`) captures a JPEG screenshot of the live animated page inside the job folder (`TANDEM_HOME/jobs/<job_id>/screenshot.jpg`), before Pause/Reset controls are clicked and without touching the user's workspace.
- **Optional visual reference (`reference_image`):** `delegate`, `delegate_many` (`BatchTaskSpec`), and the autonomous `delegate` tool accept an optional `reference_image` path (`PNG`, `JPEG`, `WebP`, `GIF`, up to 8 MiB). Tandem validates and copies it into the job folder so it persists across `job_continue`.
- **Stateless local VLM visual review (`tandem_mcp/visual_review.py`):** once functional checks, syntax, evidence, and the 40 FPS gate pass, Tandem checks for a local vision-capable model (`TANDEM_MODEL_VISION` or a loaded VLM reported by the server under `TANDEM_VISUAL_REVIEW=auto`). When available, it runs a single-shot stateless critique (bounded to 240 s or remaining job time) comparing the live screenshot against the contract (and optional `reference_image`) and sends concrete visual fixes back into the local repair loop (`TANDEM_MAX_VISUAL_REPAIRS=2`, never in the last quarter of the job time). The coding conversation stays text-only, preserving LM Studio's KV prefix cache at zero cloud token cost; text-only servers skip it cleanly with zero extra calls, and servers that reject image inputs degrade gracefully (`vision=False` remembered).
- **MCP `ImageContent` screenshot attachment:** when `TANDEM_RECEIPT_SCREENSHOT=1` (default), finished web job receipts attach the 1280x800 screenshot as MCP `ImageContent` (`image/jpeg`) so the cloud orchestrator can inspect the final look and send one short `job_continue(hint)` without writing code itself. `AUTONOMOUS_GUIDE` updated to cover `reference_image` and visual receipt review while staying under 1,100 characters.
- **`executor_status`:** reports `vision=` role routing (`TANDEM_MODEL_VISION`) and marks vision-capable models discovered on the local server.

### Benchmarks, Tests & Documentation
- New `tests/test_visual_review.py` (49 checks) added to CI (`.github/workflows/tests.yml`): `reference_image` validation and idempotent resume, `select_vision_model` routing, graceful degradation on non-vision servers, real Chromium JPEG screenshot capture, end-to-end stateless VLM repair loop with prefix-stable text-only coding history, `TANDEM_MAX_VISUAL_REPAIRS` cap, and `TANDEM_RECEIPT_SCREENSHOT` toggle.
- Updated `benchmarks/opus/run_pair.py`, `benchmarks/opus/reeval.py`, `benchmarks/opus/README.md`, and `scripts/build_site.py` with 4.2.0 visual-review flags (`--vision-model`, `--visual-review`, `--receipt-screenshot`), screenshot archiving, and local visual-review metrics.
- Updated `assets/architecture.svg`, `docs/pdf-src/architettura.svg`, `docs/ARCHITECTURE.md`, `docs/CONFIGURATION.md`, `docs/TOOLS.md`, `README.md`, and rebuilt both English and Italian architecture PDFs (`docs/tandem-mcp-architecture.pdf`, `docs/tandem-mcp-architettura.pdf`) for 4.2.0.

## 4.1.0

### Local loop: faster, and the same prompt prefix at every step
- The conversation sent to the local model now only grows at its end. The state of the work rode inside the task message and changed at every step, so the model server could not reuse its cached prompt and read the whole conversation again each time. Measured on LM Studio with Qwen 3.8 27B IQ3_S and a 23,700-token conversation: 156 s cold, 148 s with the task message edited as before, 1.1 s with the prefix unchanged. On the v3 and v4 benchmark runs this re-reading took about half of the 50,000 s of local model time. The state of the work is now added to the end of each request and never stored.
- A `write_file` stays whole in the executor context until the file changes again (a later `write_file` or `replace_in_file` of it) or the context passes 60% of its budget; once compacted it stays compacted. It used to be compacted two messages after the write, so the executor read back the file it had just written.
- Past its budget the conversation is cut once, down to 70% of it, instead of a little at every step.
- One executor reply has room for 12,000 tokens (`TANDEM_REPLY_TOKENS`) instead of 4,000. A thinking model writing a whole page used up 4,000 tokens before the end of the call: 36 calls of the v3 and v4 runs were cut off, 6,500 s of generation lost. A reply cut off by the budget with no complete tool call is now asked again with a larger budget, within the context, instead of being answered as prose.
- After a call repeated three times with the same result, the next two replies are sampled at temperature 0.7: a near greedy model repeats the same reasoning.
- Evidence that matches the files is kept from one finish to the next and looked up again each time; a quote whose line was edited away no longer counts. After a failed check the executor no longer has to cite every constraint again.

### Failed checks: the failing line is always shown
- The output of a check was cut to its last 1,500 characters. A `tandem:ui_test` prints one line per step, so a failing early step of a 20-step test fell out of the cut: the executor saw only passing steps under `exit 1`, and the `FAILED` receipt listed the test with no reason. In the pilot run one job finished 23 times claiming every step passed, and the orchestrator spent nine shell commands finding the failing step itself; 25 of the 48 browser-test failures shown to the executor in the saved benchmark runs had no failing line (4 in v4, 21 in the pilot). The cut now keeps the end of the output and, even when they come earlier, the lines that name a failure (`BAD`, `FAIL`, `ERROR`, pytest `E` lines, tracebacks, exceptions).
- A job ends as `stuck` at the third finish in a row that changed no file and failed in the same checks, or at the third in a row with the same failure after changes that did not touch it: the same failing lines word for word, and the rest of the output the same up to its numbers (timings, line numbers), so a failing value that changes still counts as progress. A warning comes one finish earlier. In the saved benchmark runs no job passed after three such failures in a row; in the confirmation run one job showed the same failing step at its second, third and fourth finish, then worked 790 s more without reaching a fifth before its time ran out. The receipt says why it stopped and lists the failing lines, so the orchestrator learns at once that the executor cannot make a check pass, or that the check is wrong, instead of after the time limit.
- When the local model failed the same way at its last two finishes or more, the `FAILED` receipt tells the orchestrator to fix the failing lines itself, or the check if it is wrong, and to call `job_continue` only with a fact the local model lacks. In the confirmation run one job showed the same failing step at its second, third and fourth finish; sent on with a hint, the local model failed the same way for another 2,100 s, then the orchestrator fixed it with three shell commands. Of the 9 jobs sent on with a hint in the saved benchmark runs, 4 passed after 2,500 to 7,300 s in all and 5 failed again; the benchmark gives each call the whole job budget, so a job sent on after running out of time always ends past the attempt budget.
- A job that fails on the model server before it saved a conversation now gives the error in its receipt and advises delegating again, not `job_continue`, which cannot continue it. In a benchmark run the GPU reset under the first call, LM Studio answered `400` while it restarted the model, and the receipt gave no reason and offered `job_continue`; the orchestrator tried it, got an error, and wrote the page itself.

### Checks that pass slowly
- A check that passes but takes more than 30 s (`TANDEM_SLOW_CHECK_S`, 0 turns it off), and more than three times what it took before the work, goes back to the executor once with its run time and the line of its output that came after the longest silence. In the confirmation run a cron parser passed its own tests in 141 s, because an expression with no possible date was searched minute by minute over 400 years; the job was accepted, and the independent check stopped the same tests after 60 s. Checks now run with unbuffered Python output, so each line reaches the pipe when it is printed. A check still slow at the next finish is accepted, and the receipt names its time in one line.

### Web check: frame rate
- An animated page must reach 40 frames per second in headless Chromium (`TANDEM_WEB_MIN_FPS`). The v3 Tandem 3D portals drew 4, 8 and 20 frames per second and one Boids page 7, where every direct page drew 60; no check saw it. A slow page goes back to the executor with what was measured: the share of time spent drawing, script functions with at least 5% of the CPU profile, and the frame rate with `shadowBlur` or `filter` turned off in a fresh load, with advice that keeps the look. It goes back twice at most and never in the last quarter of the job time; after that the receipt names the frame rate in one line.
- An FPS readout on the page that differs from the measured rate by more than a factor of two fails the check.

### Orchestrator guide
- Labels named in the user's request are kept word for word in the contract. With an English request and the Italian suffix "Usa Tandem", one v4 contract translated Play/Pause and Trails to Pausa and Scie.

### Tests
- New `tests/test_local_loop.py`: every request starts with the previous one unchanged, lazy and permanent compaction, one cut past the budget, repeats of cut replies, reply budget within the context, evidence kept and checked again, temperature after repeated calls, cleanup of conversations saved by older versions, failing lines kept when a long check output is cut, the stop after three finishes that change nothing or repeat the same failure, the receipt of a repeated failure, and a slow passing check sent back once with the line after its longest silence, and the receipt of a job that failed on the model server before it saved anything (`tests/fake_server.py` can now script a server failure).
- `tests/test_web_check.py` covers the frame rate check: a page with 45 ms frames fails with its rate, passes in warn mode, `TANDEM_WEB_MIN_FPS=0` turns it off, readouts are read next to the word, and a job sends a slow page back twice then accepts it with a note.
- `tests/test_protocol.py` checks that the state of the work ends the request and that the task message is never rewritten.

### Documentation
- Benchmark GIFs play in real time. The renderer used to play every frame for 66 ms while a frame covered 160 to 310 ms of the page, so the GIFs ran 2.5 to 4.7 times too fast, the slowest page (Tandem 3D portal) the most. Each frame now keeps the time it covered.
- Architecture PDFs (English and Italian) rebuilt for 4.0.1 from LaTeX sources now kept in `docs/pdf-src/`: 20 tools, the autonomous profile, `tandem:ui_test`, the measured savings. The old ones described 3.5.2. Every statement was checked against the code; the Italian PDF has an Italian diagram (`docs/pdf-src/architettura.svg`).
- Architecture diagram: the verification box lists UI tests. `docs/ARCHITECTURE.md` lists the `ui_test`, `web_check`, `router` and `host_runner` modules and the autonomous profile; `docs/TOOLS.md` counts 20 tools; `docs/CONFIGURATION.md` adds `TANDEM_DIGEST_TIMEOUT`, `TANDEM_CACHE_KEEP`, `TANDEM_CACHE_TTL_DAYS` and `TANDEM_HOST_TIMEOUT`.
- Benchmarks state the test machine (CPU, GPU, RAM, OS), LM Studio version and runtime, and every local model setting used.
- README section "License": MIT, copyright Alessandro Nocentini (ALENOC); forks keep the copyright notice as the MIT license requires.
- GitHub Pages site with the interactive benchmark comparison (`site/`, built by `scripts/build_site.py`, deployed by `.github/workflows/pages.yml`). It works on phones: cards instead of wide tables, stacked GIFs, horizontal filters. The Orbital and 3D portal pages of both arms run live side by side (scaled iframes, GIF fallback).
- README and docs reviewed before the repository goes public: stale reference to the removed decision report, time range of a Tandem result, `TANDEM_PROGRESS_SECONDS`, security policy link.

## 4.0.1

### Fixes
- Chromium gets 30 seconds instead of 10 to start for `tandem:ui_test` and the built-in web check: on a slow or cold machine the check reported `not_evaluated` instead of running.
- The browser tests skip their browser part when no browser can start, instead of failing.

## 4.0.0

### Autonomous profile for a minimal-cloud orchestrator
- `TANDEM_PROFILE=autonomous` exposes four tools (`delegate`, `job_continue`, `job_status`, `job_rollback`). The orchestrator writes the contract once. `delegate` blocks while the local model writes the code, runs the checks and repairs, with no cloud call, bounded by `TANDEM_JOB_SECONDS` (default 3600), `TANDEM_MAX_REPAIRS` (20) and `TANDEM_MAX_STEPS` (160).
- The receipt is one line when every check passes and every constraint has evidence (`ACCEPTED`). Otherwise it lists only what still fails, with only the failing steps of a `tandem:ui_test`.
- The autonomous tools are async and send an MCP progress notification every 30 seconds, so clients do not abort a long job. Claude Code aborts a tool that stays silent for 30 minutes; a 2,000-second probe call completed.
- Compound constraints are split by the server instead of refusing the contract: a refusal made the orchestrator write the whole contract again, its most expensive output.
- The guide asks the orchestrator to delegate new code and changes over 30 lines, to write the contract in the user's language, to state palette, layout and finish for UI work, to keep tests to what was asked, to answer after `ACCEPTED` without reading files, and never to edit files blind after a failure.

### `tandem:ui_test`
- New `snapshot` and `differs` steps check that an action has a visible effect. A `region` on `expect` limits motion checks to part of the view.
- Click, input and key steps wait 50 ms after acting instead of 300 ms. A state check right after an action is no longer raced by a running animation.

### Benchmarks
- All benchmarks run by other orchestrators are removed. The new suite in `benchmarks/opus` runs counterbalanced direct and Tandem pairs with Opus 5.5 in Claude Code (`claude -p`, isolated settings) and re-evaluates every artifact three times.
- Five tasks, three pairs each: Tandem cut the total cloud cost by 61% and the cost per successful result by 52%, with 72% fewer output tokens. Medium and large tasks saved 27-57% per success. A 5-line fix cost 10% more. Inside the time budget Tandem delivered 9 results against 11; ignoring time, both delivered 11 of 15.
- The Orbital evaluator reads `1.0×` speed readouts and `Sim s` time labels.

### Tests
- New `tests/test_autonomous.py`. `tests/test_ui_test.py` covers the new steps. Tests that only exercised the removed benchmark suites are removed; the historical portal pages and the pendulum checker used by product tests moved to `tests/fixtures`.

## 3.8.0

### Quality floor for delegated work
- `tandem:ui_test {json}`: a declarative UI acceptance test that the orchestrator writes into `verify_commands`. Tandem runs it in headless Chromium (click, input, key, wait, expect moving or static, exists, text, js, color share). It lives in the contract, so the executor cannot edit it; each failed step goes back to the executor with its observed value and is repaired locally. Receipts for the orchestrator show it as `tandem:ui_test (N steps)`.
- Strict contracts refuse a task that writes an `.html` page when its checks only parse or lint the code.
- Built-in web check: Pause followed by Reset must bring back the initial running state (unless a constraint says Reset keeps the pause), and a dark or neon page fails when more than 5% of the central canvas is near-white. The Play button is now found when its label starts with a symbol (`▶ Play`).
- `host_runner.run_host_managed(cloud_fallback_fn=...)`: when the local result still does not verify after the review, the cloud does the work itself. After a review, the host now waits for the continued job before deciding.
- A failure receipt after a `job_continue` hint tells the orchestrator to stop sending the job on and do the work itself.

### Routing
- `auto_route` estimates the local success rate of a task family (`web`, `python`, `other`) from finished jobs and routes direct when it is below `TANDEM_MIN_LOCAL_SUCCESS` (default `0.6`, used after 3 jobs).
- The lean guide asks for exact colors and the effect of every control in UI contracts.

### Fixes
- `write_file` refuses the context placeholder of an earlier write (`[compacted persisted write_file: ...]`) as file content. The executor had copied it into a source file in 2 benchmark runs.
- The wheel now ships the browser scripts (`*.mjs`), so the web check works after `pip install`.

### Benchmarks
- 3D Portal: 3/3 delegated runs passed at 41,149 cloud tokens per success, against 74,372 direct (-44.7%). Orbital: 2/3 at 38,800 against 35,488 (+9.3%), because writing the acceptance test costs more than it saves on a small page.
- The Orbital speed check uses 2.5 s windows, so a HUD showing whole seconds is measured correctly. `reeval_release.py` reports input, output and cache-read tokens and the number of fallbacks. `run_from_prompt_pair.py --no-fallback` measures the local path alone.

## 3.7.0

### Routing and host-managed execution
- Added `auto_route` (`tandem_mcp/router.py`): classifies a request as `deterministic`, `direct_or_targeted` or `delegate_local` with no LLM call, and honors `solo locale` / `read only` constraints. `TANDEM_AUTO_POLICY` selects `first_turn` (default: act directly in turn 1) or `mandatory_route`.
- Added `tandem_mcp/host_runner.py` and `TANDEM_HOST_MANAGED=1`: one cloud planning call starts the job, a local host process waits with no cloud polling, and the cloud is woken for review only when a failure needs a decision.
- Added the lean profile receipts and `TANDEM_WAIT_SECONDS` for lean calls.

### Executor efficiency
- `TANDEM_COMPACT_WRITES=1` (default): older `write_file` bodies are replaced by a short stub in the executor context, while `messages.json` keeps the full history. On the 3D Portal task this cut local tokens by 18.1% and wall time by 21.6% (3 pairs).
- `TANDEM_COMPACT_RECEIPT=1` (default): host-managed receipts start with `VERDICT:` and carry only the evidence needed for review.

### Verification
- Added a built-in Chromium runtime and animation check for web deliverables (`tandem_mcp/web_check.py`, `tandem_mcp/_web_probe.mjs`, `TANDEM_WEB_CHECK`, `TANDEM_CHROME`). Start-paused pages are resumed through their Play/Start button before motion is measured.
- New job state `not_evaluated`: a check that cannot run because a prerequisite is missing (exit code `2`) ends the job without repair attempts and never reports `verified`.

### Benchmarks
- Behavioral evaluators for the Orbital and 3D Portal demos (`check_orbital_behavioral.mjs`, `check_portal_behavioral.mjs`) and from-prompt A/B runners (`run_from_prompt_pair.py`, `run_ab_portal.py`, `run_compaction_ab.py`).
- Fixed false negatives in the Orbital evaluator (speed label read as time, value-before-label HUDs, trails timing under load) and in the Portal Orbit check (edge-on floor). Negative controls still fail.
- Added `reeval_release.py`: every artifact is evaluated three times and the report records the evaluator SHA-256.
- `docs/BENCHMARKS.md` and the README now report only the latest runs, with direct vs Tandem previews of both demos.

### Testing
- New offline suites for routing, host runner, compaction, compact receipts, `not_evaluated` and the web check. Updated outdated assertions in `tests/test_protocol.py`, `tests/test_compaction.py` and `tests/test_web_check.py`.

## 3.6.1

### Testing
- Mocked `engine.default_model` in the offline `extract_from_file` multi-chunk conflict test so `tests/test_offline.py` runs deterministically without a live LLM server in CI.

## 3.6.0

### Security & Permissions
- Added optional `read_globs` parameter to `Workspace`, `delegate`, `delegate_many`, and `BatchTaskSpec` to restrict `read_file`, `list_files`, and `search` via normalized glob matching with symlink resolution and traversal checks. Documented that `allow_run` shell commands still run against the mounted workspace.
- Enforced mandatory Bubblewrap verification in `.github/workflows/tests.yml` (`bwrap --version`, `jail_available()`, and `TANDEM_REQUIRE_JAIL=1 TANDEM_SANDBOX=secure`) and distinguished passed vs skipped counts in `tests/test_offline.py`.

### Reliability & Structured Extraction
- Fixed `rollback()` batch aggregation in `tandem_mcp/agent.py` so a batch is marked `rolled_back` only when all relevant child jobs succeed; child `partial_rollback`, running children, exceptions, missing journals, or interruptions mark the batch `partial_rollback`.
- Added deterministic multi-chunk conflict detection in `tandem_mcp/digest.py` (`_merge_dicts`, `_merge_extractions_with_conflicts`, `extract_with_conflicts`) and surfaced `CONFLICTS:` metadata in `extract_from_file` without breaking JSON Schema validity.

### Documentation & Benchmarks
- Added a mobile-friendly Mermaid delegation sequence diagram in `docs/ARCHITECTURE.md`.
- Updated `docs/TOOLS.md`, `docs/SECURITY_MODEL.md`, `docs/CONFIGURATION.md`, and `docs/BENCHMARKS.md` (with live LM Studio `qwen3.8-27b@iq3_s` phase profiling).

## 3.5.2

### Documentation
- Redesigned `README.md` for clarity, scannability, and mobile/GitHub UX (vertical Mermaid architecture diagram, 4-step flow, concise Quick Start with LM Studio example, grouped tool overview, and clear compatibility-mode security notice).
- Restructured detailed documentation into `docs/`: `GETTING_STARTED.md`, `ARCHITECTURE.md`, `TOOLS.md`, `CONFIGURATION.md`, `SECURITY_MODEL.md`, `BENCHMARKS.md`, and `COMPARISON.md`.
- Updated `docs/tandem-mcp-architecture.pdf` (English) and `docs/tandem-mcp-architettura.pdf` (Italian) to reflect the 3.5.x architecture.

## 3.5.1

### Security fixes
- Default `TANDEM_SANDBOX` to `secure` on Linux (fail-closed when Bubblewrap is unavailable) and `compatible` on non-Linux hosts; unknown profiles raise `SandboxError`.
- Replaced `--ro-bind / /` in Bubblewrap with an allowlist of system directories, empty tmpfs over `/tmp`, `/run`, and host `$HOME`, and read-only binds for the active Python runtime (`sys.base_prefix`, `sys.prefix`, and `sys.executable` symlink targets).
- Fixed `glob_match` and `_glob_to_re` prefix stripping (`_strip_rel_prefix`) so dotfiles (`.env`, `.github/...`) are not stripped to `env` or `github/...`, and rejected `..` traversal and absolute paths.

### Reliability and rollback
- Added `TANDEM_REQUIRE_FULL_BACKUP=1` to refuse `run` commands when workspace files exceed snapshot caps and block `job_feedback(accepted=True)` when changes are unbacked.
- Required `job_diff` inspection in `job_feedback(accepted=True)` whenever `backup_status` is `partially_backed` or `unbacked`.
- Marked incomplete rollbacks with state `partial_rollback` instead of `rolled_back`.
- Streamed `digest_command` output directly to `output.txt` on disk up to `TANDEM_LOG_CAP` (default 64 MiB) while keeping RAM bounded by `TANDEM_RUN_OUTPUT_CAP`.

### Structured extraction
- Merged multi-chunk `digest.extract()` results deterministically by schema (objects, nested objects, arrays, first non-null scalar) and raised `ExecutorError` if the merged result fails schema validation.

### Testing and CI
- Installed `bubblewrap` and added `scripts/verify_traps.py` to `.github/workflows/tests.yml`.
- Verified end-to-end against live LM Studio (`qwen3.8-27b@iq3_s`).
