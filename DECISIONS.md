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

### D6 - Configuration a project already has is read; the size cap is never silently off (2026-11-30)
- **Decided by:** the maintainers (v0.4.25 part A, from a field run on a project whose committed
  dev-loop.yaml an earlier plugin version wrote)
- **Context:** the schema refused `managers` as a mapping of name to `{email, kind}`, and a key
  another plugin version wrote, so `dl ci size-cap` dropped the base's whole config for its
  fallback. After `dl init`, `size.production` was empty and the cap counted nothing, quietly.
  The e2e flows asserted `dl doctor` exits 0 while its disk row read the host's real disk.
  The Settings writer rewrote agent files before dev-loop.yaml.
- **Decision:** `managers` is a list of names or a mapping of name to `{email?, kind?}`, loaded
  as the list of names; the writers keep a mapping the file holds; the init template writes the
  list. Reading the base ref's config for size-cap, a key this plugin does not know is dropped
  and named once on stderr; the working tree's config stays strict. `dl init` fills
  `size.production` from the source folders it finds (init_size.py), else a placeholder saying
  the cap is off; `dl doctor` has a red `size cap` row while it is empty; `dl ci size-cap` prints
  one OFF line (and still exits 0). The e2e flows set `cleanup.threshold_pct: 100`, the doctor's
  own input for its disk row, and give init a `src/` to find. `config_write.write` makes every
  agent text first (`agent_texts`, the helper `dl config set` now shares), writes dev-loop.yaml,
  then the agent files.
- **Alternatives:** a `DL_DOCTOR_DISK_PATH` seam (any path on the host disk reads the same
  disk); exiting 1 on an empty `production` (every adopting project's PRs red until set).
- **Consequences:** test_size_cap_fork's "a base refused elsewhere still lends its size section"
  pinned a `managers` mapping as the refusal; that mapping now loads, so the test refuses the
  base with `caps: {enabled: 3}` instead, its assertions unchanged. test_dev_loop_settings's
  failed agent-write check expected drift on `builder-frontend` (written before the config); the
  config and that file are now written first, so drift names `builder`, the file that failed. test_doctor's fixtures now
  set `size.production` (the doctor is red without it). config.py, schema.py and doctor.py were
  over 300 lines before this change and grow by 2, 11 and 4 lines.

### D7 - Hooks act only where dev-loop is used, and judge the command, not its text (2026-11-30)
- **Decided by:** the maintainers (v0.4.25 part B)
- **Context:** installed at user scope, the hooks ran in projects with no dev-loop.yaml and refused
  an interactive background command there. The rules guard took `permission_mode:
  bypassPermissions` for headless and read `&&`/`&` in a heredoc body as a background command. The
  push guard judged a lease push's HEAD in the session's start folder though the command `cd`s
  into the change worktree. `dl` was "command not found" in later turns. dl-python started the
  venv's Python twice per hook.
- **Decision:** every hooks.json command starts through `bin/dl-hook`, the one shared check: no
  dev-loop.yaml at the git top level of the hook's cwd (else the cwd) exits 0, silent. Headless is
  DEV_LOOP_ROLE set or `CLAUDE_CODE_ENTRYPOINT` in {sdk-cli, sdk-ts, sdk-py}: the signal Claude
  Code itself sets for `claude -p` and the Agent SDKs (interactive is `cli` or an IDE's name); the
  permission mode is no longer read. The background check strips heredoc bodies and empties
  quoted strings first (bash_writes.words_only). The push guard resolves the folder git runs in:
  each leading `cd <dir>`, then `git -C <dir>`. Skills and agents call
  `"${CLAUDE_PLUGIN_ROOT}/bin/dl"` (replaced by Claude Code when it loads a plugin skill or agent;
  fallback in ARCHITECTURE.md). dl-python trusts a ready venv's executable interpreter.
- **Alternatives:** a check copied into each hook (rejected by the brief); an unquoted path (keeps
  the text `dl <sub>` but breaks on a plugin folder with a space).
- **Consequences:** test_rules_guard's bypassPermissions case pinned "bypass mode alone is
  headless", which this removes: it now sets CLAUDE_CODE_ENTRYPOINT=sdk-cli (the interactive
  bypass run is pinned to pass in test_rules_guard_headless). The test suite clears
  CLAUDE_CODE_ENTRYPOINT (conftest) so a runner inside `claude -p` does not turn every test
  headless. The older text tests of skills and agents read them through `plain()`, which writes
  the call form back as `dl`; their assertions are unchanged. test_guard_no_python's pattern for
  a guard's command now allows the `dl-hook` gate between `DL_GUARD=<name>` and `bash`; the
  self-test fixture and acceptance i1 run in a folder holding a dev-loop.yaml, as a real session
  must now; acceptance x5's hook-map parser skips `dl-hook` as it skips `dl-python`. A broken ready venv is no longer
  passed over for python3: the hook fails as the venv does (rebuild with dl-bootstrap).

### D8 - The plan commit carries its records; an uncovered change is never green (2026-11-30)
- **Decided by:** the maintainers (v0.4.25 part C, from field runs)
- **Context:** the plan step committed spec, design, tasks and status by path, leaving
  proposal.md, records.jsonl (approval, recall) and incidents.md untracked. A forked
  `/dev-loop:plan` whose args opened with the command name lost its change, and the recall hook
  took `dev-loop:plan` for the change. A frontend-only change was recorded green with only
  backend steps and an empty `verify.covers`. `dl tasklist set … blocked <reason>` was refused.
  Plan files came out with mixed CRLF/LF on Windows. A lesson's area-guide refresh on a records
  commit read verify as stale.
- **Decision:** the plan commit takes the whole change folder (`git add -- <change folder>`, then
  `git commit -m "<change>: plan" -- <change folder>`). The plan skill reads its change from an
  `Arguments: $ARGUMENTS` line past a leading `/dev-loop:plan` word, else from the change worktree
  it is in; the recall hook drops a leading `/dev-loop:<cmd>` or `dev-loop:<cmd>` word. A changed
  production path no `verify.covers` glob matches makes the verify record `not_run` (red when a
  step also failed), each path printed `uncovered: <path>`; an empty `verify.covers` prints one
  WARNING line. `blocked` takes an optional reason, kept as a `- Blocked:` line under Status,
  parsed as `blocked` and shown by `dl status`; any other status refuses a reason and drops the
  line. `dl init` merges `<paths.changes>/**/*.md|*.jsonl text eol=lf` into .gitattributes. A
  lesson whose Files no area guide covers is written to no guide and `dl lesson` says so. An area
  guide changed only inside its do-not-repeat block is no source change for the done rule.
- **Alternatives:** keep `red` for an uncovered path (it hides why the run is not green).
- **Consequences:** two assertions that pinned `result == "red"` for an uncovered path now pin
  `not_run` (test_verify's no-step-covers case, test_verify_stack's integration-branch case); the
  run is still never green and exits 1. Merge-base and empty `size.production` stay `red`.

### D9 - A review round never stalls on its own verdict format (2026-11-30)
- **Decided by:** the maintainers (v0.4.25 part D1)
- **Context:** `dl review` round 1 exited 1 twice: pass A's verdict was refused because spec lines
  S6/S7 were ticked failed with no `spec-line-failed` major naming them, while pass B's findings
  were posted; the loop could not go on.
- **Decision:** a done-when line ticked failed with no matching major gets a major synthesised
  from the line (`review_verdict.py repair`: rule spec-line-failed, its `spec_id`, anchored at the
  line in its spec.md, citing the line and the tick's evidence), posted like any other finding,
  with one log line naming the ids. Any other schema fault retries the pass once with the faults
  fed back in the ask; a second failure ends the round incomplete, and the FAIL line and the
  summary name the broken fields.
- **Alternatives:** keep refusing (the stall); drop the failed ticks (a failed line read clean).
- **Consequences:** test_pr_review's `check_failed_tick_without_a_major_fails_the_round` pinned
  the refusal this removes; it now asserts the synthesised major
  (`check_failed_tick_without_a_major_gets_a_synthesised_major`). An APPROVE verdict with a
  failed tick is still a fault (retried, then incomplete).
- **Supersedes:** none

### D10 - Fast track allows one recheck of the fixes (2026-11-30)
- **Decided by:** the maintainers (v0.4.25 part D2)
- **Context:** fast track allowed one review round; a fix committed after it left the PR head
  unreviewed, so `dl host set-status` refused and no review-clean status could be set.
- **Decision:** under fast track (the integration branch's `review.fast_track`), a follow-up
  round (`REVIEW_BASE` set) is the one recheck: pr-review.sh reviews reviewed-sha..HEAD, tells the
  reviewer so, and posts only a finding that re-files an earlier one (its crid has a thread), a
  `spec-line-failed` major, or a new blocker or major whose `class` is in
  `review.fast_track_fix`; the rest is dropped, said in one log line and in the summary. Its
  clean result sets the status on the new head (its `Reviewed:` sha). What the recheck files is
  recorded as debt; there is no third round.
- **Alternatives:** an env flag for the recheck (a second switch that could disagree with the done
  rule's fast track); drop spec-line-failed too (a round would read clean with a failed line).
- **Consequences:** a new finding outside the classes is never posted by a recheck; the review
  skill's fast-track section says "at most one recheck".
- **Supersedes:** none

### D11 - set-status swaps to HEAD only when HEAD is pushed (2026-11-30)
- **Decided by:** the maintainers (v0.4.25 part D3)
- **Context:** `hosts/cli.py` put local HEAD in place of the reviewed sha when only records changed
  since, without checking HEAD was pushed; the skill sets the status before the records push, so
  the host refused although the PR head was the reviewed sha.
- **Decision:** the swap also needs HEAD to be the PR's current head on the host (`pr_get`'s
  `lastMergeSourceCommit`); otherwise, or when the PR cannot be read, the reviewed sha is used.
- **Alternatives:** push before set-status (moves the skill's order on every host).
- **Consequences:** one extra `pr_get` call on a hosted set-status with local records commits.
- **Supersedes:** none

### D12 - Fix-brief keeps Out of scope apart and asks for a test only on source (2026-11-30)
- **Decided by:** the maintainers (v0.4.25 part D4)
- **Context:** `dl review fix-brief` put the proposal's Out of scope bullets under Decisions
  (printing "Out of scope: none"), cut a wrapped bullet at its first line, and asked for a new
  failing test on every thread, a doc or record finding too.
- **Decision:** an "Out of scope" heading of its own; Decisions keeps the guardrails. A list item's
  wrapped lines are joined. The Done-when test line only for a thread on a source file; a
  thread on a doc, report or record (.md, .markdown, .rst, .txt, .adoc, .jsonl, or under
  `paths.changes`) gets "show the corrected text".
- **Alternatives:** read the diff to spot a docstring-only change (not built: the file kind is what
  the brief knows; a docstring finding on a .py still asks for a test).
- **Consequences:** test_fix_brief's Decisions assertion pinned the out-of-scope bullet there; it
  now asserts it under Out of scope and not under Decisions.
- **Supersedes:** none

### D13 - Environment-dependent tests mean the same on every machine (2026-11-30)
- **Decided by:** the maintainers (v0.4.25 part E)
- **Context:** GitHub `ci` on v0.4.24 failed three tests that are environment-dependent, not
  product faults. Two P-1 timings (branch-guard.sh, push-guard.py on a push) were strict xfails at
  ~300 ms on a dev host but medians of 0.13 s on the runner, so they XPASSed. The no-PyYAML
  rules-guard test saw empty stderr on the runner: the runner sets `CI=true`, and the CI-only
  check skips itself under `CI`, so it never reached the PyYAML load.
- **Decision:** the two P-1 rows stay xfail but non-strict, with the medians measured on the merged
  v0.4.25 tree (~306 and ~307 ms against a 0.18 s bound here); branch-guard.sh still starts Python
  twice (`dl config get`, then `dl-python` for the event). The 150 ms limit is unchanged. The
  guard-dependency helper drops `CI`, `TF_BUILD`, `PYTHONPATH` and `PYTHONHOME` from the hook's
  environment and asserts first that `import yaml` fails under that interpreter and environment.
- **Alternatives:** remove the xfails (they still fail on a dev host); skip the test under CI
  (it would then mean nothing where it matters).
- **Consequences:** a P-1 XPASS on a fast machine is reported, not failed; a faster branch guard
  (one Python start) is a follow-up that would let the mark go.
- **Supersedes:** none

### D14 - Guards fail closed where they cannot read, and the venv belongs to the plugin (2026-11-30)
- **Decided by:** the maintainers (v0.4.25 part F, F1-F5)
- **Context:** an independent review of the merged parts A-D found five ways a guard went quiet:
  the push guard read `cd "$(...)"`, `cd $WT` and `cd -` as literal folders, read no branch and let
  a bare push of protected main through; the bootstrap sat behind `bin/dl-hook`, so a project with
  no dev-loop.yaml never got the venv `/dev-loop:init` needs; `bin/dl-hook` looked only at the cwd's
  git top level, so a submodule or an older worktree of a dev-loop project ran no guard; a law
  guard's ready venv that cannot start (exit 101/103) ended in an exit Claude Code lets through;
  and an apostrophe in a `#` comment made the background check fail to parse and allow the call.
- **Decision:** (F1) a `cd` word holding `$` or a backtick, or `-` (a bare `cd` too: the shell
  splitter ends a word at a backtick), makes the push's folder unknown until an absolute `cd`; a
  bare or HEAD push whose branch cannot be read is denied, saying why. An explicit destination is
  still judged by name. (F2) `dl-bootstrap` runs ungated in SessionStart; every other hook keeps
  the gate. (F3) `dl-hook` acts when the cwd's git top level or `$CLAUDE_PROJECT_DIR` holds
  dev-loop.yaml. (F4) with `DL_GUARD` set, `dl-python` keeps the event, runs the venv without
  `exec` (still one Python start) and maps an exit other than 0 or 2 to the D3 answer for that
  guard (refuse, or for the rules guard and context gate on a call D3 lets through, loud exit 0).
  (F5) `#` starting a word drops the rest of its line, `$(( ))` is one word, and in a headless run
  a command the parser cannot read is refused in one line; an interactive session is unchanged.
- **Alternatives:** evaluate the `cd` target (runs the agent's code in the guard); keep the
  bootstrap gated and build the venv from `/dev-loop:init` (two places that build it); a run-proof
  of the venv before each guard (a second Python start per call, which part B removed).
- **Consequences:** test_hook_scope pinned "no hooks.json command runs without dev-loop.yaml" and
  "every part starts through the gate"; both now leave out the bootstrap prefix. test_rules_guard
  pinned the fail-open of an unparsable headless command; it now asserts the refusal. Known limit,
  not built: the push guard still reads a `cd` inside `( … )` as lasting to the line's end; and
  D9's APPROVE-with-a-failed-line still retries, then ends incomplete.
- **Supersedes:** none

### D15 - A recheck never loses or hides a finding; guards read the bash they meet (2026-11-30)
- **Decided by:** the maintainers (v0.4.25 part G, G1-G5)
- **Context:** an independent re-review of part F found that F7's match let a new major anywhere in
  a file take an earlier thread of its severity (posting nothing), and returned only the nearest
  candidate, so a finding whose nearest thread was already claimed was dropped and the unclaimed
  thread auto-resolved; that a threads body that does not parse left F8's filter on; that F9
  anchored a synthesised major at a spec.md line outside the PR's hunks (a host refuses it); that
  the push guard took a redirect's fd number as the `cd` folder and ignored `pushd`, `builtin cd`
  and `popd`; and that the background check read `$((nohup srv &) )` as arithmetic, `<<` in
  `(( ))` as a heredoc, and refused valid `<<\WORD`, `"$(echo "it's")"` and `$'don\'t'` headless.
- **Decision:** (G1) a re-filed blocker/major claims the nearest UNCLAIMED active earlier
  blocker/major in its file within 5 lines, either severity; one that claims none in a file that
  still has an unclaimed earlier thread is kept and posted, and that file's threads are not
  auto-resolved this round. When in doubt, keep. (G2) a threads body that is not a JSON array is a
  failed read: F8's path, filter off, said in the summary. (G3) the synthesised major is anchored at
  spec.md:<line> only when that line is inside one of the PR's hunks for spec.md, else PR-level;
  the ado, github and local adapters already post an empty `file` PR-level, now pinned by a test.
  (G4) the `cd` folder is the first non-option word after `cd` or `pushd` (`builtin` is a wrapper);
  `popd`, and a `pushd` with no folder, make it unknown. (G5) `$((` / a command-start `((` is
  arithmetic only when its inner `(` closes right before a `)`; the reader takes `<<\WORD`,
  `$( )` with its own quotes inside "...", and `$'...'` with `\'`. A truly unreadable command is
  still refused headless.
- **Alternatives:** keep F7's same-severity match at any distance (hides new defects); drop a
  finding whose candidate is claimed (loses one); ask each host whether it takes a file-level
  comment for an off-hunk line (a host call per synthesised major); a real shell parser (a
  dependency, against project law 1).
- **Consequences:** no green test was weakened. A correctly fixed earlier thread stays open for a
  round when a new blocker/major is kept in its file. Known limits, not built: a `cd` whose
  redirection comes before the folder (`cd 2>/dev/null dir`) is still misread; `(( a > b ))` still
  reads `b` as a written file in the write check (words only).
- **Supersedes:** D14's F7 match rule (same severity at any distance, or within 3 lines).

### D16 - A recheck claims exact re-files first; arithmetic and pushd read as bash runs them (2026-11-30)
- **Decided by:** the maintainers (v0.4.25 part H, H1-H5)
- **Context:** an independent re-review of part G found that a `threads` call that exits 0 and
  prints nothing left the recheck filter on (jq reads no input and succeeds), so a re-filed
  non-class major read absent and was dropped; that findings taken highest severity first let a
  new blocker near an earlier thread claim it by proximity before that thread's own exact-crid
  re-file was seen, which then folded into it, so the new blocker was never posted (every later
  round alike), and that the nearest thread could be one of another severity whose defect was
  fixed; that the background check collapsed `(( ))` / `$(( ))` holding a `$( )` or a backtick to
  one word although bash runs it, and read `while((x<<2))` as a heredoc; that the push guard read
  `pushd -n <dir>` as a move; and that the spec-hunk path had no test through pr-review.sh.
- **Decision:** (H1) an empty or whitespace-only threads body is a failed read: F8/G2's path,
  filter off, said in the summary; a PR with no threads is `[]` from the host. (H2) the round's
  findings are matched in two passes before any is posted: (1) a finding whose crid names an active
  earlier thread claims it; (2) every other blocker/major whose crid is unknown claims the nearest
  unclaimed active earlier blocker/major in its file within 5 lines, same severity first, then the
  nearest (ties by file and line, so the input order never matters). G1's keep rule applies after
  pass 2. (H3) `(( ))` / `$(( ))` whose inner text holds `$(` or a backtick is not arithmetic: its
  words are read; a `((` right after `while`, `if`, `for` or `until` is arithmetic. (H4) `pushd`
  with `-n` or any option other than `--` is no move; `pushd +N` / `-N` makes the folder unknown.
  (H5) an end-to-end test pins the spec-hunk anchoring through pr-review.sh.
- **Alternatives:** treat an empty body as "no threads" (hides the failed read again); keep the
  one-pass match and only re-order exact re-files first (the nearest-thread pick would still take
  another severity's thread); a real shell parser (a dependency, against project law 1).
- **Consequences:** no green test was weakened. D15's known limit "a proximity claim can take a
  thread an exact-crid re-file later in the same round also names" is closed by H2 and removed from
  D15. A new blocker/major with no fast-track class that claims no thread in a file whose threads
  are all claimed is still dropped by the recheck, as before. The keep rule now runs after every
  claim, so it no longer posts a new style finding because a thread claimed later in the round
  looked unclaimed when that finding was read.

### D17 - When in doubt, refuse: a raw `&` scan and a literal-path `cd`; a failed match is no green (2026-11-30)
- **Decided by:** the maintainers (v0.4.25 part I, I1-I4)
- **Context:** three review rounds in a row (F, G, H) found the hand-written shell reader in
  `bash_writes.py` missing a background command after the last round's fix (a heredoc swallowing
  lines, arithmetic spans: `x=$(( $(nproc) << 1 ))\nmake -j$x &`, `if true; then((x<<2)); fi\n
  nohup srv &`). Patching it form by form was not converging. The push guard read `pushd -` as no
  move although bash goes back to the previous folder, so `cd <main> && cd <wt> && pushd - && git
  push origin HEAD` pushed main while the guard judged the worktree. The recheck handed every
  thread to jq as one argument: on a long PR (~300 threads in Git Bash, ~900 on Linux) jq failed
  with "Argument list too long", the unchecked failure read as no findings, nothing was posted and
  auto-resolve marked every active thread in the reviewed files fixed, exit 0. Two findings at one
  file and line could tie in the claim sort, and a spec-line-failed finding claimed a nearby spec
  thread by proximity although spec lines do not move with code fixes.
- **Decision:** (I1) in a headless run the background check is the reader's verdict OR a second,
  independent raw scan of the whole text: a lone `&` (not `&&`, `>&`, `&>`, `<&`, `|&`, `&>>`)
  outside '...' and "..." and backslash escapes, by a quote state machine that knows nothing of
  heredocs, arithmetic or comments. A hit the reader did not explain is refused in one line naming
  its line:col. Two hardenings beyond the brief, same rule: inside "..." an `&` counts once a `$(`
  or a backtick opened there (bash runs it), and a quote never closed is read as a literal
  character and the scan goes on after it (a stray `'` in a heredoc hides nothing). The reader stays
  and still names nohup/setsid/disown. Interactive sessions are unchanged. This supersedes the
  form-by-form approach of D14/D15/D16's background items (they stay, as the reader). (I2) a
  `cd`/`pushd` word moves to a known folder only when it is a literal path (no `$`, backtick, `~`,
  glob or brace character, no leading `-` or `+`), optionally after `--`; `pushd -n <path>` is no
  move; every other form (`-`, `+N`, `-N`, any other option such as `cd -P`, no folder, `popd`)
  makes the folder unknown, so a bare or HEAD push is denied. (I3) the threads (`mine`), both
  passes' findings and the summary text reach jq through files (`--slurpfile`, `--rawfile`), never
  argv; a failed merge, a failed crid or per-finding jq step, or a failed match makes the round
  incomplete: non-zero exit, `review_ok=0`, no auto-resolve, said in the summary and the FAIL line.
  (I4) the pass-2 sort key adds the finding's crid and message, the final order adds crid; a
  spec-line-failed finding takes no part in pass 2 or the keep rule (exact crid only).
- **Alternatives:** keep patching the reader per form (three rounds did not converge); a real
  shell parser (a dependency, against project law 1); keep `cd -P`/`-L` as known moves (each option
  read is another form to get right; when in doubt, refuse).
- **Consequences:** the accepted cost: a bitwise `&` in arithmetic, an `&` in a heredoc body and
  an `&` in a comment are refused headless (use the Write tool for file contents). Three cases of
  `test_rules_guard_headless.py` pinned exactly that removed behaviour (`build && test & done` and
  `x & y` in heredoc bodies, `ls # it's & done`) and were moved to `test_rules_guard_headless_i.py`
  as refused-headless, passing-interactive cases; `&&`-only heredoc, comment and arithmetic cases
  were added there as allowed. `cd -P <dir>` in `test_push_guard_cd.py` was a "moves the push"
  case; it is now unknown (still denied, with the "cannot be read" reason) and is tested in
  `test_push_guard_i.py`. No other test changed. Known limit: `cd 2>/dev/null` with no folder reads
  the fd number `2` as the folder (a pre-existing gap; a missing folder has no branch to read, so a
  bare push there is still denied).
  Single finding comments still go to jq as `--arg` (one message each, far below any argv limit).

### D18 - The safety net knows no quoting; the folder reader is a strict whitelist (2026-11-30)
- **Decided by:** the maintainers (v0.4.25 part J, J1-J5)
- **Context:** a re-review of part I found D17's raw `&` scan fooled the way the reader is: it still
  tracked "...", `$'..'`, `$( )` nesting and escapes, so `pid="$(nohup ./srv --dir "$d" >/dev/null
  2>&1 & echo $!)"`, `echo "$(sleep 60 "x" &)"`, a `# don't` comment or `it's` heredoc line before
  `nohup ./srv &`, `echo $'\'' ; sleep 60 & echo 'x'` and `srv --sep=a\>&` (`\&&`, `\|&`) all
  passed headless. `coproc` starts a background process with no `&` and returned before either
  check. The push guard's folder reader read `cd <wt> extra` (bash fails, stays put), `(cd <wt> &&
  true)` (a subshell) as lasting moves, and never saw a `cd` that was not a segment's first word
  (`{ cd <main>; }`, `X=1 cd <main>`, `>/dev/null cd <main>`). The recheck's `.findings` extraction
  per pass was unchecked: a failed pass-B step left `fb.json` empty, `[...] + null` merged, B's
  findings were dropped and auto-resolve marked its threads fixed, exit 0. Two findings sharing
  crid and message but not rule or class still tied in the claim sort.
- **Decision:** (J1) headless, the raw scan is quote-blind but for one form: a single-quoted span
  that opens and closes on one line; an `&` in it is ignored. A `'` with no closing `'` on its line
  is a plain character. An `&` after an odd number of backslashes is literal; `&&`, `>&`, `<&`,
  `&>`, `&>>`, `|&` count only when the other character is unescaped. Every other `&` is lone and
  refused (the message says to rewrite it: "and", or single quotes on one line). Hardening beyond
  the brief, same rule: a span counts only while no `"`, backtick or `$'` came before it in the
  text and no earlier `'` was left open, because past those a `'` may be text bash does not read
  as a quote (`echo "it's" ; sleep 60 & echo 'x'`, a multi-line '...' whose second line holds
  `it's ... & ... 'x`). This supersedes D17's quote tracking. (J2) `coproc` as a word is refused
  headless, read raw. (J3) the push guard splits the line on unquoted `&&`, `||`, `;`, `|`,
  newline; a piece moves the folder to a known path only when it is exactly `cd <literal>` or
  `pushd <literal>` (optionally `builtin` before, `--` before the path, trailing redirections
  after); `pushd -n <literal>` alone is no move; any other piece naming `cd`, `pushd` or `popd`
  makes the folder unknown. `<literal>`: no `$`, backtick, glob, `{`, shell operator character,
  leading `-`/`+`/`~` (a `~` inside a word is literal: `ABCDEF~1`). (J4) each pass's findings
  extraction is checked; a failed, empty or null result of a pass that ran makes the round
  incomplete (`review_ok=0`, no auto-resolve, exit 1), both passes alike. (J5) `$f|tojson` is the
  last pass-2 claim key and `tojson` the last final sort key.
- **Alternatives:** keep tracking quotes in the scan (fooled again by each new form); a real shell
  parser (a dependency, against project law 1); "unknown for the rest of the line" with no way back
  (would break the green F1 case `cd $WT && cd <abs wt> && git push origin HEAD`: an exact move to
  an absolute literal still makes the folder known again).
- **Consequences:** the accepted cost, headless only: an `&` inside double quotes, `$'..'`, heredoc
  bodies, comments, multi-line single quotes and arithmetic is refused (`git commit -m "A & B"`),
  and so is a single-quoted `&` that comes after any `"`, backtick or `$'` on the line
  (`git commit -m "x" && curl 'a?b=1&c=2'`). Two cases of `test_rules_guard_headless.py` (a
  python heredoc with `os.system("a && b &")`, `echo "nohup x &" && echo "setsid"`) and one of
  `test_rules_guard_headless_i.py` (`echo "a & b"`) and one of `test_rules_guard.py`
  (`echo "run & wait"`) pinned the removed behaviour; they moved to
  `test_rules_guard_headless_j.py` as refused-headless, passing-interactive cases. A `cd` with
  more than one trailing redirection (`cd <wt> >/dev/null 2>&1`) stays a known move, as the green
  G4 test pins. Any piece naming `cd` (even `git commit -m "cd into x"`) makes a later bare or HEAD
  push on that line unknown, so denied. The per-finding jq step (~714) was already closed by
  `pipefail` in part I; its forced-failure test is added. Interactive sessions are unchanged.
- **Supersedes:** D17's quote tracking in the raw scan (I1); the rest of D17 stands.

### D19 - Close the remaining families with blunt rules, not more parsing (2026-11-30)
- **Decided by:** the maintainers (v0.4.25 part K, K1-K4)
- **Context:** a re-review of part J hunted unusual shell forms. The guards defend against an
  agent's mistakes, not an adversary, and a bash reader can never be complete, so each family is
  closed by a blunt "when in doubt, refuse or unknown" rule, never by teaching the reader another
  form. In the review script, the per-finding loop read its findings from `jq -c '.[]'` in a
  process substitution whose exit status bash never sees (a failure read no findings, auto-resolve
  marked earlier threads fixed, exit 0), and each finding's fields came from five unchecked jq
  calls (a failure gave an empty crid, the re-filed finding never entered `newcrids`, its thread
  was resolved). The push guard's folder reader took a `cd` inside a comment, heredoc, pipe,
  subshell, `$( )`, `if` body, `$'..'`, failed redirection, function or after `&&`/`||` as a
  lasting move. `<(..)`, `>(..)`, a quoted `coproc` and an `&` inside `eval '..'` or `bash -c '..'`
  start a background process with no `&` the raw scan counted.
- **Decision:** (K1) the matched findings are written to a file by `jq -c '.[]'` and that step is
  checked; each finding's eight fields come from ONE checked jq call, NUL-separated (read with
  `mapfile -d ''`); a wrong field count or an empty or `null` crid is a failure. Every failure here
  sets `review_ok=0`, so nothing is auto-resolved and the round exits 1. The audit of every jq in
  `pr-review.sh` whose output decides what is posted or resolved:
  checked before part K: the threads read (`mine`), each pass's `.findings` (J4), the merge (I3),
  `with_crids` (each crid and `.ln`/`.crid` step under `pipefail`, the `MATCH` slurp);
  checked now (K1, each with a forced-failure test in `test_review_recheck_k.py`): the findings
  list, the per-finding fields, `crid_status` in the post decision, `crid_auto` and `crid_tids` in
  the reopen, the fast-track keep check (`recheck_keeps` returns 2 on a jq error: the finding is
  kept and the round fails), and the auto-resolve list of active threads (to a file, checked).
  Fail-safe, not checked: the summary thread id (`stid`: a failure posts a new summary instead of
  editing), the skip thread id (`crid_tid skip`: a failure leaves the skip notice), the summary's
  `total`, `sumA` and usage line (text only), `files_seen` (a failure reads as "not 0"; the pass
  is still judged by J4), the earlier-findings list for the follow-up prompt (prompt text only)
  and `FT_CLASSES` (a failure makes the keep check fail, which K1 now catches).
  (K2) a `cd`/`pushd` move is KNOWN only when the whole command contains none of `#`, `<<`, `(`,
  `)`, `{`, `}`, backtick, `$(`, `$'`, `|` (any form, so `||` and `|&` too) and none of the words
  `if then else elif fi for while until do done case esac function`, and the move piece is joined
  to what follows by `&&`; its only allowed trailing redirection is to `/dev/null` or `&N`. In
  every other case a line that names `cd`, `pushd` or `popd` anywhere has an UNKNOWN folder for
  the whole line: a bare or HEAD push is denied, an explicit `git push origin <branch>` is still
  judged by name. (K3) headless only: a process substitution `<(` or `>(` anywhere is refused;
  `coproc` is a word next to `"` and `'` too; when the command holds `eval` or a shell (`bash`,
  `sh`, `zsh`, `dash`, any path) with a `-c` argument, single-quoted spans are not exempt from the
  raw `&` scan. (K4) `;&` and `;;&` are case terminators, not a lone `&`. D18 says the
  single-quote exemption lapses "on the line"; it lapses for the rest of the command (D18 is not
  edited); the refusal now says the single-quoted form works only before any other quoting in the
  command.
- **Alternatives:** teach the reader each new form (fooled again by the next one); a real shell
  parser (a dependency, against project law 1); in K1, an `@tsv` line (it escapes the message's
  newlines and tabs, which are posted as written).
- **Consequences:** the accepted costs: `cd <wt>; git push origin HEAD` is unknown, so denied on a
  protected branch (write `cd <wt> && git push origin HEAD`); any `#`, `|`, parenthesis, brace,
  backtick or compound word on a line that also names `cd` makes a bare push there unknown
  (`cd <wt> && git push origin HEAD # done` is denied); a `cd` redirected anywhere but `/dev/null`
  or `&N` is unknown. Headless, `diff <(a) <(b)` and any `<(`/`>(` text (even quoted) is refused,
  and so is a single-quoted `&` in a command that also holds `eval` or `sh -c`. A failed jq in
  the finding path now fails the round (exit 1) where it was silently green. No existing test
  pinned removed behaviour; none changed.
- **Known limits:** the guards are a net for an agent's mistakes, not a sandbox. Any shell form not
  named in D17, D18 or here that hides a background start or a folder change (an alias, a sourced
  file, a variable holding a command, a function defined in an earlier call) is a known limit, to
  be fixed when seen in the field.

### D20 - The last unchecked reads, and clearer refusals (2026-11-30)
- **Decided by:** the maintainers (v0.4.25 part L, L1-L4)
- **Context:** a re-review of part K found `with_crids` in `pr-review.sh` still read a finding's
  file, line and rule with three unchecked jq calls whose output decides the crid: a failed line
  read gave line 1, so in a normal round an open thread's finding was re-filed as a new thread at
  line 1 and the old thread resolved, exit 0. D19's audit listed `with_crids` as checked; only its
  crid and `.ln`/`.crid` steps were. The push guard's unknown-folder refusal still said the `cd`
  was not to a literal path when, since K2, the usual cause is a line that is not plain. The rules
  guard matched `eval` as a path segment (`tests/eval/x.py`), lifting the single-quote exemption,
  and missed `-c` inside an option cluster (`bash -ce`). A NUL in a finding's message gave nine
  NUL-separated fields and failed every round holding it.
- **Decision:** (L1) `with_crids` reads the three fields in ONE jq call, NUL-separated (read with
  `mapfile -d ''`), checked; a failure or a field count other than 3 exits the loop's subshell 1,
  so the match fails, the round is incomplete (exit 1) and nothing is resolved. The D19 audit's
  "checked before part K: `with_crids`" is corrected (D19 is not edited): its field reads were
  unchecked until now; checked now (L1, forced-failure tests in `test_review_recheck_l.py` in a
  normal and a fast-track round). (L2) the refusal names why the folder is unknown (the line holds
  one of `# << ( ) { } \` $( $' |`, a compound keyword, or `;` between the `cd` and the push; or
  the `cd` is not to a literal path) and the way out: push by name (`git push -u origin <branch>`)
  or run `cd <wt> && git push -u origin HEAD` as its own command. (L3) `eval` counts only as a
  command word: at the start or after whitespace, `;`, `&`, `|`, `(`, and before whitespace or the
  end; a `c` anywhere in a shell's single-dash option cluster counts as `-c` (`-ce`, `-ec`). (L4)
  the jq calls that build a NUL-separated record strip NUL from every field first.
- **Alternatives:** one jq call per field, each checked (three calls where one does); escaping a
  NUL in the message instead of stripping it (a NUL has no use in a posted comment).
- **Consequences:** a failed field read in `with_crids` now fails the round where it was silently
  green. `pytest tests/eval/x.py -k 'a&b'` passes headless again (as in 0.4.24); `bash -ce '..&'`
  is refused headless. A finding's message loses any NUL it held. The unknown-folder refusal no
  longer says "a `cd`/`pushd` to anything but a literal path"; no test pinned that text, none
  changed.
- **Known limits:** as D19, and: push-guard does not see `\cd` or `c\d` as a move (the folder stays
  the one the command started in); rules-guard does not see `"bash" -c` or `$SHELL -c` as a shell,
  so single quotes there stay exempt from the raw `&` scan.

### D21 - The launcher hands its source in through its own variable, never a PYTHONPATH join (2026-12-03)

- **Context:** on Windows (Git Bash), `dl doctor`'s hook self-test and `dl ci size-cap` start a
  nested `dl`, which failed with "No module named dev_loop": `shed_plugin_path` compared `C:/x/src`
  with `C:\x\src` and kept it, and `bin/dl` joined PYTHONPATH with `:`, which a native Windows
  Python does not split on. `dl ci hooks-selftest` ran hooks with `shell=True` (cmd.exe there).
  Four review rounds each found another PYTHONPATH shape a separator join got wrong on some
  Windows shell (a posix list, MSYS2's own posix Python, a relative first entry, arguments left
  unconverted under `MSYS2_ARG_CONV_EXCL`).
- **Decision:** `bin/dl` runs `DL_SRC="$root/src" exec "$py" -c "$run" "$@"`; `$run` pops
  `DL_SRC`, puts it first on `sys.path` and runs `dev_loop` through `runpy.run_module(...,
  run_name="__main__", alter_sys=True)`. The person's PYTHONPATH is never touched. `DL_SRC` is one
  path, which Git Bash converts for a native program as it converted 0.4.25's PYTHONPATH.
  `shed_plugin_path` compares normalised paths (it still serves `dl.cmd` and the settings pane,
  which set PYTHONPATH). `dl ci hooks-selftest` runs each hook with `bash -c`, as Claude Code does.
- **Alternatives:** choosing the separator from `uname` (wrong for MSYS2's own Python), asking the
  Python for `os.pathsep` (one more interpreter start per call, and the user's list still had to
  be converted by shape), passing `src` as an argument (not converted under
  `MSYS2_ARG_CONV_EXCL`).
- **Consequences:** the plugin's `src` comes before the working folder on `sys.path` (a `dev_loop`
  folder there can no longer shadow it). Two tests that asserted the old `-m dev_loop` form word
  for word assert the new form with the same intent (the venv's Python runs the `dev_loop`
  module; `bin/dl` and `dl.cmd` run the same module).
- **Known limits:** with `MSYS_NO_PATHCONV=1` exported, Git Bash converts nothing and a posix root
  still fails, as in 0.4.25. The launcher's Windows conversion is tested with sh fakes on posix
  only; no CI job runs Windows.

### D22 - A round's fix is judged against its base with the merged integration point merged in (2026-12-03)

- **Context:** `dl record ... round` refuses a round whose fix cut an assertion, or changed source
  with no test, and read the fix as `git diff <base>`. After the PR merged its integration branch
  between rounds, that diff held the integration branch's own changes: an assertion it reworded
  read as cut, and the round was refused (found switching a project onto the plugin).
- **Decision:** the fix is the net diff from `git merge-tree --write-tree <base> <point>` to the
  working tree, where `<point>` is the merge-base of the integration ref and HEAD (the integration
  commit the PR has merged). The base itself is used when nothing was merged since, the
  integration branch already holds the fix (a merged PR, a trunk push), the virtual merge
  conflicts or fails (git before 2.38), or there is no integration ref.
- **Alternatives:** excusing lines the live integration ref dropped and demanding the ones it added
  (refused a PR that had not merged them; let a cut through when the same text was dropped
  elsewhere); the PR's own non-merge commits (no netting across commits; blind to a cut in a
  conflict resolution).
- **Consequences:** a merge of the integration branch is no longer read as the fix; a cut in a
  conflict resolution, a commit or the working tree still is. An assertion the integration branch
  added that the PR's merge adapts (say, to a renamed function) now reads as cut: the rule says an
  integration assertion is only added to, so the round is refused until the PR adds the adapted
  line beside it or a person pauses the thread.
- **Known limits:** a base that reached the integration branch before others changed it there
  returns the check to the base (the original false refusal can come back then); a file the
  virtual merge conflicts on is judged against the base's own copy (since 0.4.29; before, one
  conflict anywhere returned the whole check to the base); "the integration branch already holds the
  fix" is read by commit ancestry, so a fix that landed as a squash, rebase or cherry-pick and was
  then merged back is not seen as the fix; on a criss-cross history `merge-base` picks one base;
  `merge-tree` leaves unreachable objects that `git gc` prunes.

### D23 - A moved version pin is no cut (2026-12-05)

A project's check carries its version, and its tests pin it (`== ("v10", ...)`). When a merge of the integration branch brings the same check at a newer version, the PR's own version moves on and every pinning assertion moves with it. The round guard read that as a cut and refused the round and its lessons, with no way through but a stale assertion. A removed assertion now counts as kept when an added line equals it with each quoted version literal (`"v<n>"` or `'v<n>'`) masked, when the line holds exactly one such literal. A line with several is compared as written (masking both sides of `newer("v10", "v11")` would let it become the always-true `newer("v11", "v11")`), and each moved line takes one added line of its own (two pinned cases folded into one is a cut). Known limit: when the literal is the whole expected value, a containment or inequality check can loosen through it (`"v10" in out` to `"v1" in out`); the direction of the move is not checked either. The review reads those.

### D24 - Validation is strict but for the bin/ warning the plugin keeps (2026-12-05)

Claude Code 2.1.336 added a validator warning: claude.ai refuses a plugin with files in its bin/ folder. The plugin keeps them: Claude Code puts bin/ on PATH, which is how `dl` runs in a session and in the hooks. `--strict` turns that warning into a failure, so the 0.4.30 release CI went red with no change of ours. CI now runs `tools/validate.sh`, which fails a failed validation and every warning but that one (`tests/test_validate_script.py`); the plugin directory's own checks (an icon) never changed the result and still do not. Moving bin/ is the upgrade path if publishing on claude.ai is wanted.

### D25 - A named version or revision token moves too (2026-12-06)

D23 kept a moved quoted `"v<n>"`. Projects pin other versioned things the same way: a headline set (`HEADLINE_VERSION == "h18"`) or a parameters revision (`params.revision == 81`), and a merge of the integration branch moves them on just as it moves a check's version. When a named version or revision (an identifier ending in `version` or `revision`, any case, at a word start or after `_`) is compared for equality with a token (`==`, `is`, or `expect(name).toBe(...)`; a bound or `!=` pins nothing and could go vacuous, and so does a negated equality: a line holding `!`, or `not`, `false` or `falsy` in any case and anywhere (`assertFalse`, `toBeFalsy`, `not_`; a word like `note` refuses too), moves nothing on this path. A lone quoted `"v<n>"` on such a line still moves under D23, as it did before), and that token, a quoted letter-and-digits literal or a bare integer, is the line's only one, its digits are masked before the lines are compared. The name must be the comparison's own side in the code: a name in a comment or a message, an argument (`get_version(3)`) or a word like `conversion` lets nothing move, and the token keeps its form (`"h18"` to `18` is a cut). A bare number on any other line (`== 1` to `== 2`) is still a cut, as is `len(versions)`. Known limit, as in D23: the direction of the move is not checked, and a compared identifier ending in `version` that is no pin (`max_version == 3`) can move its number; the review reads those. Also known: a name, operator and number written inside a string or a call argument (`run(version == 3)`) can move; `__version__` and, on this path, a quote style flipped in the same change are refused (false refusals, not weakenings); a lone quoted `"v<n>"` follows D23, which masks the quotes too.

### D26 - A project may name its pin references (2026-12-07)

Some projects make tests read a check's version from a table built from the code (`VERSIONS["id"]`), so a version bump never breaks a test another change wrote. Moving a test onto that table drops its literal (`== "v39"` to `== VERSIONS["id"]`), and the round guard read that as a cut: it is one, by the guard's own measure, since the assertion now holds for any version. That trade is the project's to make, so it is opt-in: `review.pin_references` lists the references (written up to their opening bracket: `VERSIONS[`, `pinned(`) that may stand in for a literal, and is read only from what the PR cannot write: `pr` must be the open PR the host holds for this branch (`pr-for-branch`: never a closed PR; on GitHub never another fork's, while Azure DevOps matches a same-named fork branch too, a PR someone else opened) and the host names its target (`pr-get`), the remote must be one `.git/config` lists (`git remote`), the provider must not be `local` (its PR records are in the tree), and the working tree's config must be the one at the fork from `refs/remotes/<remote>/<target>` byte for byte, the references then read from that target's config. So a config the PR changed in any round or before the first, an untracked or locally edited one, a host that cannot say, or a `pr=` naming another branch's PR all mean none, said once on stderr. A reference must end in the bracket it opens (`[` or `(`); any other entry is ignored. A removed assertion holding exactly one quoted version literal, on a line that does not negate, is kept when an added line equals it with that literal replaced by exactly one stand-in: at most one `name.` prefix, a named reference, one quoted key and the bracket the reference opened (`pins.VERSIONS["id"]`). It is an allowed shape, not a banned list: a reference in a comment, a message, a tuple, a chain or beside an operator is no stand-in. Each such line takes an added line of its own, shared with D23 and D25 one to one. Default: none, the strict behaviour. Known limits, which the review reads: the guard cannot tell that the key names the check the test is about (`VERSIONS["other"]`), that the one prefix is a module and not the object under test (`result.VERSIONS["id"]`), or that another line rebinds the reference; a literal that sat inside a longer string becomes a broken string, never a passing one. Local repository edits outside the tree defeat both D26 and `review.fast_track` (which still reads the integration branch the config names, as since 0.4.33): an `update-ref` of a remote ref, a remote added to `.git/config`, a PR opened into a branch the author created and pushed, or a second open PR from the same branch into another one. The review and the host's branch policies read those. The rules live in `records/pin_moves.py`.

### D27 - The settings pane's live card is a summary (2026-12-07)

The Live status card drew every line `dl status` printed, 449 on a large project, and an open-debt line for every change, a zero included. The owner chose a summary: one line counting the changes and those that need action, then at most eight of those, each its name and what it needs (`missing:`, `owed:`, `blocked:`, open debt above zero, a `warning:`, a verify that is anything but green: red, `not_run` or free text), and `… and N more (dl status)`. A verify that did not run is listed: not run is never shown as nothing to do. The full list stays `dl status`.
