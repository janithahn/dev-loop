# Decision log

One entry per decision, newest last. A decision that changes an earlier one says so and links it.
Record it here, in the repository, not in chat or memory.

## Entry format

### D<n> - <short title> (<yyyy-mm-dd>)
- **Decided by:** <who>
- **Context:** <why it came up>
- **Decision:** <what was chosen>
- **Alternatives:** <what was considered, and why not>
- **Consequences:** <what changes, what it costs>
- **Supersedes:** <D id, or none>

## Decisions

### D1 - Adopt the dev loop (on adoption)
- **Decided by:** the maintainers
- **Context:** work is planned, built, reviewed and recorded in small steps.
- **Decision:** changes follow propose, plan, build, verify, review loop, archive.
- **Alternatives:** none recorded.
- **Consequences:** every change leaves records beside its spec.
- **Supersedes:** none

### D2 - Tests make their environment explicit (2026-11-27)
- **Decided by:** the maintainers
- **Context:** CI ran red on ubuntu-latest: its git names a new branch `main`, `pip install -e .`
  puts `dl` on PATH (so a scratch project's githooks really run and refuse commits on `main`), and
  the runner has no `claude` CLI, which `dl doctor`'s tools row asks for.
- **Decision:** a scratch repository in a test names its branch (`git init -b <name>`); a set-up
  commit on a protected branch skips the project's githooks (`-c core.hooksPath=/dev/null`), as
  the hooks have their own tests; a test that expects a green `dl doctor` puts a stub `claude`
  first on PATH. An environment test (AT K-5, no PyYAML) is an expected failure only where
  its condition holds (`xfail(<PyYAML absent>, strict=True)`), not everywhere.
- **Alternatives:** weaken the doctor assertions, or relax the pre-commit guard on `main`: both
  hide what the product does.
- **Consequences:** the suite gives the same result on a dev machine and on a CI runner.
- **Supersedes:** none

### D3 - Hooks run the plugin venv's Python; a law guard that cannot check refuses (2026-11-27)
- **Decided by:** the maintainers (v0.4.24 part D, from a fresh Windows field run)
- **Context:** on Windows the hooks' bare `python3` was another interpreter with no PyYAML and the
  venv never built (a 60 s cap on `python -m venv`), so the config loader exited and the branch
  guard, the rules guard, the brief contract and the context gate all failed open.
- **Decision:** every Python hook runs through `bin/dl-python`: the venv's interpreter (posix
  `venv/bin/python`, Windows `venv/Scripts/python.exe`) once ready, else one stderr line and
  python3. The bootstrap caps venv creation at 600 s, not 60 (hooks.json gives it 1200 s), and
  leaves `venv.failed` on failure, read by the launcher, the self-test and `dl doctor`. A missing
  dependency refuses: the branch guard and the brief contract always; the rules guard for a call
  that names a guarded file, its CI-only check (reached by every Bash call) open and loud; the
  context gate denies a subagent's call and lets a main session's through loud. Refusing every
  call a main session makes would leave nobody a shell to run the bootstrap with.
  No Python that runs at all (part E): `dl-python` proves each candidate with `-S -c ''` (a
  Store `python3` alias exits 9009), and hooks.json names each law guard by `DL_GUARD=<name>`;
  with none that runs, dl-python answers that policy in the shell (exit 2, or 0 with a
  systemMessage), a guarded file found by `records.j|proposal.m`, a subagent by its `agent_id`.
- **Alternatives:** keep failing open and loud (the field run shows nobody reads it); refuse
  everywhere (deadlocks the session that must repair it).
- **Consequences:** three tests that pinned the open door now pin the refusal
  (test_hook_errors, test_dev_loop_gate_live, test_dev_loop_context_gate); the systemMessage they
  asserted is kept beside the deny. Acceptance i3 (a hung python3) sets the cap to 60 s through
  DL_BOOTSTRAP_TIMEOUT and reads the failure from the last stderr line, after the progress lines.
  Test parsers that read a hook's file from its command skip `dl-python`.
- **Supersedes:** none

### D4 - `dl config set` edits one line; `dl propose` works offline (2026-11-27)
- **Decided by:** the maintainers (v0.4.24 part D)
- **Context:** `dl config set` went through the Settings writer, which rewrites dev-loop.yaml to
  its non-default keys and keeps a .bak beside it, in the repository. `dl propose` waited on a
  fetch from an unreachable host with no way on.
- **Decision:** `dl config set` edits the key's line in place (config_set.py, PyYAML only: no
  round-trip library is a dependency), proves the new file loads to the validated values, and
  replaces the file atomically with no .bak; the Settings page writer is unchanged (part B).
  `dl propose` fetches with a 20 s timeout and, on failure, branches from the local integration
  branch, said in one line; with no local branch it still exits 1 (test_propose's failed-fetch
  case now sets that up).
- **Alternatives:** ruamel.yaml (a new dependency, against project law 1).
- **Consequences:** a value under a flow mapping replaces that mapping's line whole; a key the
  line edit cannot place is refused, nothing written. Acceptance c11 now asserts no .bak (it
  asserted one) and l2's unreachable-remote refusal is set up with no local integration branch.
- **Supersedes:** none

### D5 - On Windows, dl starts from the plugin venv, never a bare `bash` (2026-11-30)
- **Decided by:** the maintainers (v0.4.24 part E, from an independent review)
- **Context:** the settings pane and `bin/dl.cmd` fell back to a bare `bash` before the venv was
  built. A default Git for Windows puts only `Git\cmd` on PATH, so that `bash` is WSL's
  (System32) or none: every pane row showed bash's error and Save failed, with no banner.
- **Decision:** on win32 the pane runs what `bin/dl.cmd` runs once the venv is ready
  (`<plugin data>/venv/Scripts/python.exe -m dev_loop`, PYTHONPATH the plugin's `src`, an argv);
  else the bash `CLAUDE_CODE_GIT_BASH_PATH` names; else it starts nothing and shows the one
  banner saying the environment is not built and how to build it. `bin/dl.cmd` before the venv
  prints that fix and exits 1. `dl config set` writes dev-loop.yaml before any agent file, so a
  refused write retargets no agent.
- **Alternatives:** look for Git Bash under Program Files (a guess at an install path).
- **Consequences:** two assertions that pinned the bare `bash` now pin its absence:
  settings-run.test.ts (no venv, no env var: no launch) and test_dl_cmd (no `bash "%~dp0dl"`).
- **Supersedes:** none
