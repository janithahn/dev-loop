// The settings pane's hover help: one entry per row the pane draws, keyed by the row's id (the
// dev-loop.yaml key, the env name, or the toggle). The meaning comes from the README's
// Configuration table and the defaults file; a test fails when a drawn row has no entry here.
export type Help = {
  label: string // the row's name in plain words
  what: string // What it is
  todo: string // What you need to do
  effect: string // What changing it does
}

const NEXT = 'Written to .claude/settings.local.json; applies next session'

export const HELP: Record<string, Help> = {
  'host.provider': {
    label: 'Host',
    what: 'Where pull requests live: ado or github',
    todo: 'Nothing here; it is read-only and set in dev-loop.yaml',
    effect: 'dl pr, the review and dl land talk to this host',
  },
  'gh login': {
    label: 'GitHub login',
    what: 'Whether gh is logged in; the github host runs through it',
    todo: 'If absent, run gh auth login in a terminal',
    effect: 'Read-only: the pane checks presence and never reads the token',
  },
  'host.org': {
    label: 'Organisation',
    what: 'The host organisation; on github, the owner',
    todo: 'Set the org or owner the repository lives under',
    effect: 'Pull requests are opened and read under it',
  },
  'host.project': {
    label: 'Project',
    what: 'The host project the repository belongs to',
    todo: 'Set it on ado; it may stay empty on github',
    effect: 'Pull requests are opened and read in that project',
  },
  'host.repo': {
    label: 'Repository',
    what: "The repository's name on the host",
    todo: 'Set the repository pull requests open in',
    effect: 'dl pr opens pull requests against it',
  },
  'branches.integration': {
    label: 'Integration branch',
    what: 'The branch changes merge into',
    todo: 'Leave main unless your team merges elsewhere',
    effect: 'Pull requests target it and dl land merges into it',
  },
  'branches.release': {
    label: 'Release branch',
    what: 'The branch integration is released to',
    todo: 'Leave empty when there is no release branch',
    effect: 'dl pr and dl land refuse it as a pull request target',
  },
  workers: {
    label: 'Workers',
    what: 'Per worker: checkout, worktrees and never globs',
    todo: 'Edit it in dev-loop.yaml; the pane only shows it',
    effect: 'dl worker runs one machine worker from its entry',
  },
  build: {
    label: 'Build',
    what: 'parallel: how many tasks a build runs at once',
    todo: 'Edit it in dev-loop.yaml; the pane only shows it',
    effect: 'A higher number runs more tasks at once',
  },
  'size.cap': {
    label: 'Size cap',
    what: 'Production lines one PR may carry',
    todo: 'Leave 200 unless your team agreed another cap (50-1000)',
    effect: 'PRs over it are refused by dl pr and the size-cap gate',
  },
  'size.advise': {
    label: 'Split advice',
    what: 'Production lines above which a split is advised',
    todo: 'Leave 100, or set 10-200 and no more than the cap',
    effect: 'Above it a split is advised; nothing is refused',
  },
  'review.fast_track': {
    label: 'Fast track',
    what: 'One review round in place of the full review loop',
    todo: 'Leave off unless your team agreed to one round',
    effect: 'On: serious findings fixed, the rest recorded as debt',
  },
  'briefs.enforce': {
    label: 'Agent briefs',
    what: 'What a brief missing a required section does',
    todo: 'Pick warn or block',
    effect: 'warn says the gap and allows the call; block refuses it',
  },
  'verify.runner': {
    label: 'Verify runner',
    what: 'The command that runs one verify step, e.g. docker compose run app',
    todo: 'Leave empty to run each step directly',
    effect: 'Every step but the host steps runs after it',
  },
  'verify.affected': {
    label: 'Affected tests',
    what: 'A command printing the tests a change affects',
    todo: 'Leave empty to always run steps in full',
    effect: "Fills a step's {affected}; dl land still gates on full runs",
  },
  telemetry: {
    label: 'Send telemetry',
    what: 'Sends Claude Code and dev-loop telemetry over OTLP; off by default',
    todo: 'Turn on only if your team collects it, and set the endpoint',
    effect: `Adds or removes five env keys. ${NEXT}`,
  },
  OTEL_EXPORTER_OTLP_ENDPOINT: {
    label: 'OTLP endpoint',
    what: 'Where telemetry is sent',
    todo: 'Set the collector address your team gave you',
    effect: NEXT,
  },
  OTEL_RESOURCE_ATTRIBUTES: {
    label: 'Resource attributes',
    what: 'Labels sent with every telemetry record',
    todo: 'Give key=value pairs, comma-separated',
    effect: NEXT,
  },
  OTEL_EXPORTER_OTLP_HEADERS: {
    label: 'Auth header',
    what: "The exporter's auth header; it holds your token",
    todo: 'Set it in your user settings env, never here',
    effect: 'The pane shows only whether it is present',
  },
}
