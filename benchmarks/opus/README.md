# Opus 5.5 benchmarks

Direct vs Tandem pairs with Opus 5.5 as the orchestrator in Claude Code. Results and method: [docs/BENCHMARKS.md](../../docs/BENCHMARKS.md).

## Running a campaign

Defaults: executor `qwen4-35b-a3b-gsq-rco-iq3_xxs` on the Strata server at `http://127.0.0.1:8080/v1` (`BENCH_EXECUTOR`, `BENCH_LM_URL`). With the tandem arm selected, `run_pair.py` first calls `GET <lm-url>/models` and stops unless the executor is listed and, when a status is given, `loaded`. The run metadata records the server URL, the executor row, the `/health` JSON and the Strata command line.

```sh
cd benchmarks/opus
# Standard campaign (live 1280x800 screenshot attached on web receipts; local VLM auto-used if loaded):
../../.venv/bin/python run_pair.py --pairs 3 --tag strata_qwen4

# One arm only (a Tandem arm can be rerun alone after a fix):
../../.venv/bin/python run_pair.py --pairs 3 --arms tandem --tag strata_qwen4_tandem

# Explicit orchestrator effort and local context size:
../../.venv/bin/python run_pair.py --pairs 3 --tag strata_qwen4_ctx --effort high --context 65536

# With an explicit dedicated local VLM for stateless visual review:
../../.venv/bin/python run_pair.py --tasks py_cron,web_boids,gen_orbital,gen_portal_spec --pairs 3 --tag strata_qwen4_vlm --vision-model <vlm-id>

# Re-evaluate every artifact 3x with the immutable evaluators (several run dirs are merged;
# records marked "superseded" are skipped):
../../.venv/bin/python reeval.py REEVAL_STRATA.json runs/<run_dir> [runs/<run_dir> ...]

# Render real-time comparison GIFs from the chosen workspaces:
node render_gifs.mjs \
  runs/<run_dir>/workspaces/gen_portal_spec__p1__direct gifs/portal_direct.gif \
  runs/<run_dir>/workspaces/gen_portal_spec__p1__tandem gifs/portal_tandem.gif \
  runs/<run_dir>/workspaces/gen_orbital__p1__direct gifs/orbital_direct.gif \
  runs/<run_dir>/workspaces/gen_orbital__p1__tandem gifs/orbital_tandem.gif

# Build the GitHub Pages site from the new report:
../../.venv/bin/python ../../scripts/build_site.py ../../_site
```

Default tasks: `py_discount,py_cron,web_boids,gen_orbital,gen_portal_spec`.

`run_pair.py` flags and variables:
- `--arms direct,tandem`: arms to run, in the counterbalanced order of each pair.
- `--effort <level>` (`BENCH_EFFORT`, default empty): passes `--effort <level>` to `claude`; empty keeps the CLI default. Recorded in the metadata ("default" when empty).
- `--context <n>` (`BENCH_CONTEXT`, default empty): sets `TANDEM_CONTEXT` in the Tandem MCP server; empty leaves the server default. Recorded as `tandem_context` ("server" when unset).
- `--vision-model <id>` (`BENCH_VISION_MODEL`): sets `TANDEM_MODEL_VISION` inside the Tandem MCP server.
- `--visual-review auto|on|off` (`BENCH_VISUAL_REVIEW`, default `auto`): sets `TANDEM_VISUAL_REVIEW`.
- `--receipt-screenshot 1|0` (`BENCH_RECEIPT_SCREENSHOT`, default `1`): sets `TANDEM_RECEIPT_SCREENSHOT` and preserves captured `screenshot.jpg` files in `runs/<run_dir>/screenshots/`.

Isolation: `claude -p` runs with an environment stripped of every `CLAUDE*` variable except the login and provider ones (`CLAUDE_CODE_OAUTH_TOKEN`, `CLAUDE_CONFIG_DIR`, `CLAUDE_CODE_USE_BEDROCK`, `CLAUDE_CODE_USE_VERTEX`), every `TANDEM_*`, `MCP_*` and `AI_AGENT` variable, and every `ANTHROPIC_*` variable except `ANTHROPIC_API_KEY` and `ANTHROPIC_AUTH_TOKEN` (the removed names, never values, are in the metadata). Each attempt works in `/tmp/tandem-bench/<run_id>/<tag>`, outside the repository, and the workspace is copied to `runs/<run_dir>/workspaces/<tag>` afterwards (without `node_modules` and `.git`).

Infrastructure failures (no result from `claude`, or an API, overload, rate-limit or auth error) set `infra_error` on the record and count as unsuccessful; `reeval.py` carries `infra_error` and `cost_missing` into its rows and reports `cost_missing` per arm instead of a partial cost total.

## Results

The 4.4.0 report: [`REEVAL_STRATA.json`](REEVAL_STRATA.json) takes `gen_orbital` and `gen_portal_spec` (both arms) from `runs/20261211-154354_strata_qwen4_polish` (released Tandem 4.4.0 with the polish hint), run with Strata started with `--vision`, so the local model accepts images and can review screenshots. For `py_discount`, `py_cron` and `web_boids` it takes the Direct arm from `runs/20261210-222916_strata_qwen4` and the Tandem arm from `runs/20261211-030604_strata_qwen4_tandem`. The old orbital and portal records were removed from those two runs (see `removed_tasks` in their `results.json`); they stay in git history. The first Tandem pass of the first run is marked `superseded` in its `results.json` and re-evaluated apart in [`REEVAL_STRATA_FIRST_PASS.json`](REEVAL_STRATA_FIRST_PASS.json).

Each run keeps `results.json` (cost, tokens, tools used, local job metrics, evaluator verdict), the full `claude -p` transcripts, captured screenshots, and the produced files. The Tandem code snapshot and job stores are not committed.
