import { atom, read, update } from 'claude-code'
import type { EngineInterface, Register } from 'claude-code'

import { OFF, TELEMETRY, isOn, patchEnv, readEnv } from './settings-env'
import { NOT_BUILT, dlLaunch, venvPython } from './settings-run'
import type { Launch } from './settings-run'
import { parseRows, ranDlInit, redsSignature, shouldAutoOpen } from './settings-setup'
import type { SetupRow, View } from './settings-state'
import {
  ATTRS, BRIEFS, ENDPOINT, FAST, GH, PROJECT, PROVIDER, PULLS, SHOWN, VERIFY, drawPane, isChanged,
} from './settings-view'

const ID = 'dev-loop-settings'
const TITLE = 'dev-loop'
const ROWS = [...PROJECT, ...PULLS, ...VERIFY]

const EMPTY: View = {
  values: {}, drafts: {}, live: 'not run', note: '', telemetry: false, hasHeader: false,
  setup: [], openedSig: '', saved: '', refusals: {}, startError: '', platform: '', version: '',
}
// Change the tag when View's fields change: it declines what an earlier version stored.
const view = atom({ plugin: 'dev-loop', key: 'settings' } as const, EMPTY, {
  shape: 'view-3',
})
let timer: { cancel: () => void } | undefined
// How dl is started here (settings-run.ts): read once per refresh from the engine's platform.
// None: on win32 neither the plugin venv nor CLAUDE_CODE_GIT_BASH_PATH, and the banner says so.
let launch: Launch | undefined = { argv: ['dl'], env: {} }

async function findLaunch($: EngineInterface): Promise<string> {
  const info = await $.session.info().catch(() => ({ platform: undefined }))
  const platform = info.platform ?? ''
  if (platform !== 'windows') {
    launch = dlLaunch(platform, '')

    return platform
  }
  const env: Record<string, string> = await $.process.hookEnv().catch(() => ({}))
  const python = await venvPython($, env.CLAUDE_PLUGIN_DATA ?? '')
  const bash = await $.env.get('CLAUDE_CODE_GIT_BASH_PATH').catch(() => undefined)
  launch = dlLaunch(platform, env.CLAUDE_PLUGIN_ROOT ?? '', python, bash)

  return platform
}

// A dl that cannot start is said once, in the banner, not as every row's value.
// An argv array, never spread beside `$`: the engine refuses `$` in a call with a spread.
const dl = ($: EngineInterface, argv: string[]) =>
  (launch ? $.process.run([...launch.argv, ...argv], { env: launch.env })
    : Promise.reject(new Error(NOT_BUILT))).catch(async (error: unknown) => {
    const startError = String((error as Error)?.message ?? error) || 'no reason given'
    await update($, view, v => ({ ...v, startError }))

    return { exitCode: 1, stdout: '', stderr: '', started: false }
  })

async function locate($: EngineInterface): Promise<void> {
  const platform = await findLaunch($)
  await update($, view, v => ({ ...v, platform, startError: '' }))
}

async function doctor($: EngineInterface): Promise<SetupRow[]> {
  const ran = await dl($, ['doctor', '--json'])
  const setup = parseRows(ran.exitCode === 0 ? ran.stdout : '')
  await update($, view, v => ({ ...v, setup }))

  return setup
}

// `dl doctor --json` only, so session.start can decide auto-open without the full refresh.
async function loadSetup($: EngineInterface): Promise<SetupRow[]> {
  await locate($)

  return doctor($)
}

const KEYS = [...ROWS, ...SHOWN, FAST, BRIEFS, PROVIDER]
const UNREAD = "could not read dl's answer (dl config get --json); press Re-check"

// Every row in one dl start (`config get --json`): a start costs seconds on Windows. A key dl
// refuses shows its refusal line, as a lone `config get` printed it.
async function readValues($: EngineInterface): Promise<Record<string, string>> {
  const ran = await dl($, ['config', 'get', '--json', ...KEYS])
  let got: Record<string, { value?: string, error?: string }> = {}
  let failed = 'started' in ran ? '' : ran.stderr.trim()
  try {
    got = ran.exitCode === 0 ? JSON.parse(ran.stdout) : {}
  } catch {
    failed = [UNREAD, failed].filter(Boolean).join(': ')  // never blank: blank reads as unset
  }
  const shown = (key: string) => {
    const one = got[key]
    if (one?.error !== undefined) return `dev-loop config: ${one.error}`

    return (one?.value ?? failed).trim()
  }

  return Object.fromEntries(KEYS.map(key => [key, shown(key)]))
}

// Open and Re-check run all of it at once; the 30 s tick re-reads the rows only, since doctor
// and status take tens of seconds on a large project.
async function refresh($: EngineInterface, full = true): Promise<void> {
  if (full) await locate($)
  const [values, status, ran] = await Promise.all([
    readValues($),
    full ? dl($, ['status']) : undefined,
    full ? dl($, ['--version']) : undefined,
    full ? doctor($) : undefined,
  ])
  // Exit code only: `gh auth status` may print the token, so its output is dropped unread.
  if (values[PROVIDER] === 'github') {
    const gh = await $.process.run(['gh', 'auth', 'status']).catch(() => ({ exitCode: 1 }))
    values[GH] = gh.exitCode === 0 ? 'present' : 'absent'
  }
  const env = await readEnv($)
  values[ENDPOINT] = env[ENDPOINT] ?? ''
  values[ATTRS] = env[ATTRS] ?? ''
  // Presence only: the value is never kept, drawn or sent anywhere.
  const hasHeader = (await $.env.get('OTEL_EXPORTER_OTLP_HEADERS')) !== undefined
  await update($, view, v => ({ ...v, values, hasHeader, telemetry: isOn(env) }))
  if (!status || !ran) return
  const live = status.exitCode === 0 && status.stdout.trim() ? status.stdout.trim() : 'not run'
  const version = /^dl (\S+)/.exec(ran.stdout)?.[1] ?? ''
  await update($, view, v => ({ ...v, live, version }))
}

const say = ($: EngineInterface, note: string) => update($, view, v => ({ ...v, note }))
const without = (map: Record<string, string>, id: string) =>
  Object.fromEntries(Object.entries(map).filter(([key]) => key !== id))

// Typing clears that row's refusal and any "Saved" mark.
const edit = ($: EngineInterface, id: string, text: string) => update($, view, v => ({
  ...v, drafts: { ...v.drafts, [id]: text }, refusals: without(v.refusals, id), saved: '',
}))

async function save($: EngineInterface, id: string): Promise<void> {
  const before = await read($, view)
  if (!isChanged(before, id)) {
    await update($, view, v => ({ ...v, drafts: without(v.drafts, id) }))

    return
  }
  const draft = before.drafts[id] ?? ''
  const isEnv = id.startsWith('OTEL_')
  if (isEnv) await patchEnv($, { [id]: draft || null })
  else {
    const ran = await dl($, ['config', 'set', id, draft])
    if ('started' in ran) return // the banner says why
    if (ran.exitCode) {
      // The refusal line, under its row, kept with the draft.
      const line = ran.stderr.trim() || `${id}: refused`
      await update($, view, v => ({ ...v, refusals: { ...v.refusals, [id]: line } }))

      return
    }
  }
  await update($, view, v => ({
    ...v, drafts: without(v.drafts, id), refusals: without(v.refusals, id), saved: id,
  }))
  await refresh($)
  if (isEnv) await say($, `${id} saved; applies next session`)
}

// A pressed choice is a draft saved at once: a refusal shows as any refused value does.
async function choose($: EngineInterface, id: string, value: string): Promise<void> {
  await edit($, id, value)
  await save($, id)
}

async function toggle($: EngineInterface): Promise<void> {
  const { telemetry } = await read($, view)
  await patchEnv($, telemetry ? OFF : TELEMETRY)
  await refresh($)
  await say($, 'Telemetry changes apply to the next Claude Code session.')
}

async function openPane($: EngineInterface): Promise<void> {
  await refresh($)
  timer?.cancel()
  // Each tick re-reads, and ends a row's brief "Saved" mark.
  timer = $.clock.every(30_000, () => void refresh($, false).then(() =>
    update($, view, v => ({ ...v, saved: '' }))))
  await $.ui.open({ id: ID, title: TITLE })
}

// Open the pane when a required row is red, but only when its set of reds differs from the set
// the pane last opened on, so one session is not nagged twice over the same gap.
async function autoOpen($: EngineInterface, setup: SetupRow[]): Promise<void> {
  const sig = redsSignature(setup)
  const { openedSig } = await read($, view)
  if (!shouldAutoOpen(setup) || sig === openedSig) return
  await update($, view, v => ({ ...v, openedSig: sig }))
  await openPane($)
}

export const register: Register = on => {
  on('session.start', async ($, e, next) => {
    await $.command.register({ name: 'dev-loop-settings', description: 'Open the dev-loop settings pane' })
    // A fresh session may auto-open once; forget what an earlier session opened on.
    await update($, view, v => ({ ...v, openedSig: '' }))
    await autoOpen($, await loadSetup($))

    return next(e)
  })

  // Right after `dl init` runs in a Bash tool call, re-check and open the pane if a gap remains.
  on('tool.call', { tool: 'Bash' }, async ($, e, next) => {
    const out = await next(e)
    if (ranDlInit(e.command)) await autoOpen($, await loadSetup($))

    return out
  })

  on('command.run', { command: 'dev-loop-settings' }, async $ => {
    await openPane($)

    return { text: 'dev-loop settings opened.' }
  })

  on('ui.close', async ($, e, next) => {
    if (e.id === ID) timer?.cancel()

    return next(e)
  })

  on('ui.render', { component: 'Pane', requestId: ID }, async ($, e) => {
    const { Box, Text, Input, Button } = $.ui.resolve(e)

    return drawPane({ Box, Text, Input, Button }, await read($, view), {
      edit: (id, text) => void edit($, id, text),
      save: id => void save($, id),
      choose: (id, value) => void choose($, id, value),
      toggle: () => void toggle($),
      recheck: () => void refresh($),
    })
  })
}
