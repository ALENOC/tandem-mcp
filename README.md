<div align="center">

<h1>Tandem MCP</h1>

<img src="assets/logo.svg" alt="Tandem MCP logo: a tandem bicycle, two riders on one frame" width="240">

<p>
  <a href="https://github.com/ALENOC/tandem-mcp/releases"><img src="https://img.shields.io/github/v/release/ALENOC/tandem-mcp" alt="GitHub Release"></a>
  <a href="https://github.com/ALENOC/tandem-mcp/actions/workflows/tests.yml"><img src="https://img.shields.io/github/actions/workflow/status/ALENOC/tandem-mcp/tests.yml?branch=main&amp;label=tests" alt="CI"></a>
  <a href="pyproject.toml"><img src="https://img.shields.io/badge/python-3.11%2B-blue.svg" alt="Python 3.11+"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-blue.svg" alt="License: MIT"></a>
</p>

</div>

Tandem MCP lets the model in your chat hand part of a coding task to a model running on your own machine. A typical request is “fix this function, leave the tests alone, and show me the diff.” The cloud model decides what to hand off. The local model does the edit, and Tandem returns the changes and test results for review.

## Connect your agent

Tandem runs as a local MCP server over standard input and output (stdio). The installer registers it with **Claude Code**, **Codex** and **Antigravity**. You can also register the same server manually in **Gemini CLI** or another client that can launch a local stdio server. Each client handles its own tool permissions. [Setup and manual configuration](docs/GETTING_STARTED.md#3-register-with-your-mcp-client)

## How a delegated edit works

<p align="center"><a href="assets/architecture.svg"><img src="assets/architecture.svg" alt="Delegation from the chat agent to Tandem and the local model. The four steps are described below."></a></p>

1. **Your agent sets the task.** Say you ask it to fix a discount calculation. The agent can call `delegate` with the goal, the file the worker may edit and the test to run.
2. **Tandem asks the local model.** The server sends the task and relevant context to your model endpoint, keeping the prompt prefix stable so the local server reuses its KV cache. The model can ask to read a file, propose an edit or request a command.
3. **Tandem applies the edit and checks it.** The server handles those tool calls inside the workspace limits. It runs the requested test and records the result and the diff. Command isolation depends on the configured sandbox.
4. **Your agent reviews the result.** It can inspect the diff and test output, report a failure or request a rollback. For a read-only question, it can use a digest tool and ask for the relevant lines directly.

[Architecture in detail](docs/ARCHITECTURE.md) · [Workspace and sandbox permissions](docs/SECURITY_MODEL.md)

## Why a server, and not just a prompt?

You could tell your agent to call the local model itself, for example with `curl` against LM Studio. It works, but it saves little and checks nothing.

| | Agent calls the local model directly | Through Tandem |
| --- | --- | --- |
| **Who writes the files** | The local model answers with text. The agent reads it and writes it to disk, paying output tokens, the most expensive kind, for code it did not write. | The local model edits the files itself through tools. The code never passes through the cloud model. |
| **Who runs the repair loop** | The agent. Each failed test is one more cloud turn: read the error, write a new prompt, read the new answer. | Tandem, locally. It runs the checks, keeps the failing lines even in long outputs, stops early if the worker repeats the same failure three times, and returns one line at the end. |
| **What gets checked** | Whatever the agent remembers to check, after it has read the output. | Every job: checks run before the edit and must pass after it, slow passing checks go back once, test files are read-only and restored if touched, each constraint needs a cited line, and web pages are checked in headless Chromium against a 40 FPS floor with live 1280x800 screenshot capture, optional local VLM visual review of defects and finish (against the contract or a `reference_image`), and screenshot attachment on the receipt; any other graphic output (3D models, images, interfaces) is reviewed the same way from the renders listed in `preview_images`. |
| **What the local model may touch** | Anything the agent's shell can reach. | Only the files in `write_globs` and the commands in `allow_run`, in a Bubblewrap jail on Linux. Outbound symlinks are refused and secrets are masked in tool output. |
| **Undo** | By hand, or with git if the work was committed. | `job_rollback` restores the original bytes from the job journal. |
| **Long jobs** | A shell call that runs for an hour hits the client timeout. | Progress notifications keep the call alive. Job state is stored on disk, and a failed job can go on with `job_continue`. |

In short: without a server, the agent still reads and writes everything the local model produces, so most of the cloud cost stays. Tandem keeps that traffic on your machine and returns only the verdict.

## Does it save cloud tokens?

Yes, on medium and large work. With **Opus 5.5** as the orchestrator in Claude Code and the autonomous profile, Opus writes a contract once. The local model, **Qwen4 35B A3B** served by **Strata** on one 16 GB GPU, then writes the code and repairs it against the checks with no cloud call, and Opus gets back one line plus, on web work, a 1280x800 screenshot. Over five tasks with three pairs each (15 attempts per arm), Direct delivered **14/15** and Tandem **15/15**, and Tandem cut the total cloud bill by **49%** and the cost per successful result by **53%** (`$0.136` against `$0.288`), using **69% fewer output tokens**. The py, cron and boids tasks ran on Tandem 4.3.0 with a text-only local model; the orbital and portal tasks were rerun with vision on Tandem 4.4.0 (commit `68f2845`).

| Task | Cloud saving with Tandem |
| --- | ---: |
| 5-line bug fix | none (42% more\*) |
| Cron parser module with tests | **51%** |
| Boids web simulation | **42%** |
| Orbital web simulation | **66%** (49% on total spend\*\*) |
| 3D neon portal | **64%** |
| **All tasks** | **53%** (49% on total spend) |

Saving on the cloud cost per working result, at list prices, with failed attempts counted. Report [`REEVAL_STRATA.json`](benchmarks/opus/REEVAL_STRATA.json): every artifact was checked three times by independent evaluators that neither arm sees, and all 30 verdicts agreed.

\* The first Tandem attempt ran on a cold cloud prompt cache (`$0.134`); the other two cost about 7% more than Direct.

\*\* Direct lost one orbital attempt, which makes its cost per success higher.

The trade-offs:

- **Quality:** Direct 14/15, Tandem 15/15. The Direct miss is orbital pair 1: the trails toggle changed only 11 sampled pixels, the evaluator wants at least 15. With 3 pairs per task, a 1-success gap is not decisive. Direct is still richer on orbital pair 1 (rings, moons and glows, a titled HUD); the portal pair-1 pages are comparable in richness and both run at 60 FPS.
- **Time:** a Tandem result takes a median of 2.7 to 18 minutes on medium and large tasks, against 48 seconds to 1.9 minutes direct. All 15 Tandem attempts took 114 minutes, all 15 Direct attempts 15.
- **Small edits do not pay:** Tandem tells Opus to do edits under about 30 lines itself.
- **How the arms ran:** py, cron and boids come from two earlier runs: Direct from the first, Tandem rerun alone on Tandem 4.3.0 after a `tandem:ui_test` pixel-region bug (so those arms ran hours apart). The first Tandem pass of those three tasks, re-checked the same way, gave 9/9 at `$0.117` per success against `$0.181` direct (**-35%**; the headline Tandem arm on the same tasks gives -36%) ([`REEVAL_STRATA_FIRST_PASS.json`](benchmarks/opus/REEVAL_STRATA_FIRST_PASS.json)). Orbital and portal are a new run with both arms in counterbalanced pairs; the old orbital and portal results were removed from the repository and stay in git history.
- **Local visual review (orbital and portal only):** after the checks pass, the local model looks at the live 1280x800 screenshot as a front-end designer, sends fixes back, and the checks and the 40 FPS floor run again after every round. It ran three rounds in 5 of the 6 Tandem jobs and never passed a page, which costs local time only (median 29 s per review). It found real defects the checks do not see (a wrapped button label, a square crystal, a dark triangle in the portal core), and also made false claims that the executor skipped. Py, cron and boids ran text only, with no local review. Opus still saw the screenshot on every web receipt.
- **Three fixes came after the run:** the larger budget on a repeated Strata 502 (7 of 22 review requests were repeats), clicks on a point in `tandem:ui_test` (orbital pair 1 Tandem ended `blocked` on a canvas click before any review; the evaluator passed the page), and the receipt note about local rounds (Opus sent one `job_continue` each on orbital pair 3 and portal pair 3 because of a stale note). The benchmark did not run with these fixes.

Test machine: Intel Core i9-9900K, AMD Radeon RX 6800 series GPU with 16 GB VRAM, Strata 0.2.29 (HIP engine) running `qwen4-35b-a3b-gsq-rco-iq3_xxs` (with `--vision` for the orbital and portal run) with a 262,144-token context (32,768 tokens resident on the GPU), int8 KV cache and 3-token speculative decoding. [Full hardware and model settings](docs/BENCHMARKS.md#test-machine-and-local-model)

[All results and method](docs/BENCHMARKS.md) · [Interactive comparison, also on mobile](https://alenoc.github.io/tandem-mcp/)

### 3D neon portal

<table>
  <tr>
    <th width="50%">Direct (pair 1)</th>
    <th width="50%">With Tandem (pair 1)</th>
  </tr>
  <tr>
    <td><img src="benchmarks/opus/gifs/portal_direct.gif" width="100%" alt="3D portal written directly by Opus"></td>
    <td><img src="benchmarks/opus/gifs/portal_tandem.gif" width="100%" alt="3D portal written by the local model through Tandem"></td>
  </tr>
  <tr>
    <td align="center">$0.46 cloud · 1.9 min · passed · 60 FPS</td>
    <td align="center">$0.15 cloud · 19 min · passed · 60 FPS</td>
  </tr>
</table>

Both draw every element the prompt asks for. Direct is a subtler neon wireframe with glow; Tandem is bolder, with filled translucent faces, a cyan and magenta grid and a bright core. Different looks, comparable richness.

### Orbital simulation

<table>
  <tr>
    <th width="50%">Direct (pair 1)</th>
    <th width="50%">With Tandem (pair 1)</th>
  </tr>
  <tr>
    <td><img src="benchmarks/opus/gifs/orbital_direct.gif" width="100%" alt="Orbital simulation written directly by Opus"></td>
    <td><img src="benchmarks/opus/gifs/orbital_tandem.gif" width="100%" alt="Orbital simulation written by the local model through Tandem"></td>
  </tr>
  <tr>
    <td align="center">$0.30 cloud · 69 s · failed (trails toggle)</td>
    <td align="center">$0.17 cloud · 5.4 min · passed</td>
  </tr>
</table>

Direct is richer here (planets with rings, moons and glows, a titled HUD, a usage hint), but this Direct attempt fails the evaluator's trails toggle check. The Tandem attempt ended blocked before any visual review, so it shows no review rounds. Pair 1 is shown for both tasks, not picked for looks.

## Try it

Start a local OpenAI-compatible model server and load a model. LM Studio usually listens at `http://127.0.0.1:1234/v1`, Ollama at `11434`, llama.cpp and Strata at `8080`; Tandem finds the one with a loaded model. You will also need Python 3.11 or newer and, for secure command execution on Linux, Bubblewrap.

```sh
git clone https://github.com/ALENOC/tandem-mcp
cd tandem-mcp
python3 -m venv .venv
.venv/bin/pip install .
.venv/bin/python scripts/install.py
```

Restart your MCP client, open a project and try a read-only request:

> Use Tandem to find where this project validates its input. Give me the file names and line numbers.

For a first edit, pick a failing test and tell the worker which file it may change:

> Use Tandem to fix the discount calculation in discount.py. Keep the tests unchanged, run them, and show me the diff.

For manual setup or a different model endpoint, see [Getting Started](docs/GETTING_STARTED.md) and [Configuration](docs/CONFIGURATION.md). The tools are listed in the [tool reference](docs/TOOLS.md).

## License

[MIT](LICENSE). Copyright (c) 2026 Alessandro Nocentini ([ALENOC](https://github.com/ALENOC)). As the MIT license requires, forks and derivative works must keep this copyright notice and the license text.

[Changelog](CHANGELOG.md) · [Security policy](SECURITY.md)
