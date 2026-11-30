import { expect, test } from 'claude-code/testing'

import { HELP } from './settings-help'
import { ROW, doctorAnswer, open, seed, v02 } from './settings-seed'
import type { Ran, Run } from './settings-seed'

type Node = { type?: string, key?: string, props?: Record<string, unknown>, children?: unknown[] }

// Every keyed Box under the drawing whose key starts `row-`: one per settings row the pane draws.
function rowIds(node: unknown, found: string[] = []): string[] {
  if (typeof node !== 'object' || node === null) return found
  const el = node as Node
  const key = el.key ?? (el.props?.key as string | undefined)
  if (typeof key === 'string' && key.startsWith('row-')) found.push(key.slice(4))
  for (const child of el.children ?? []) rowIds(child, found)

  return found
}

const count = (text: string, part: string): number => text.split(part).length - 1

test('every drawn row has a help entry with its three lines, revealed on hover', async ($, on) => {
  seed(on, { text: '' }, [], { answer: argv => v02(argv, { 'host.provider': 'github' }) })
  const ui = await open($)

  const tree = await ui.drawn()
  const ids = rowIds(tree)
  expect(ids).toContain('size.cap')
  expect(ids).toContain('gh login')
  expect(ids).toContain('telemetry')
  expect(ids.length).toBeGreaterThan(17)
  for (const id of ids) {
    const help = HELP[id]
    expect(help === undefined ? `no help for ${id}` : 'ok').toBe('ok')
    const text = JSON.stringify(await ui.find({ key: `row-${id}` }))
    expect(text).toContain(help?.what ?? '-')
    expect(text).toContain(help?.todo ?? '-')
    expect(text).toContain(help?.effect ?? '-')
  }
  const drawn = JSON.stringify(tree)
  expect(drawn).toContain('"display":"none"')
  expect(drawn).toContain('"hover":{"display":"flex"}')
  expect(HELP['size.cap']?.what).toBe('Production lines one PR may carry')
  await ui.unmount()
})

test('Save is offered only while the draft differs from the saved value', async ($, on) => {
  seed(on, { text: '' }, [])
  const ui = await open($)

  expect(await ui.find({ key: 's-size.cap' })).toBeUndefined()
  await ui.input({ key: 'f-size.cap', text: '300', kind: 'change' })
  expect(await ui.find({ key: 's-size.cap' })).toBeDefined()
  await ui.input({ key: 'f-size.cap', text: 'value-of-size.cap', kind: 'change' })
  expect(await ui.find({ key: 's-size.cap' })).toBeUndefined()
  await ui.unmount()
})

test('a saved row shows Saved and a refused row shows its refusal under the row', async ($, on) => {
  const config: Record<string, string> = { 'size.advise': '100' }
  seed(on, { text: '' }, [], { answer: argv => v02(argv, config) })
  const ui = await open($)

  await ui.input({ key: 'f-size.advise', text: '120', kind: 'change' })
  await ui.press({ key: 's-size.advise' })
  expect(JSON.stringify(await ui.find({ key: 'row-size.advise' }))).toContain('Saved')
  expect(config['size.advise']).toBe('120')
  await ui.unmount()
})

test('dl that cannot start is one banner with reason and fix, not a line a row', async ($, on) => {
  seed(on, { text: '' }, [], { failDl: 'spawn dl ENOENT' })
  const ui = await open($)

  const tree = JSON.stringify(await ui.drawn())
  expect(count(tree, 'dl could not start')).toBe(1)
  expect(tree).toContain('spawn dl ENOENT')
  expect(tree).toContain('Re-check')
  expect((await ui.find({ key: 'f-size.cap' }))?.props.value).toBe('')
  expect(JSON.stringify(await ui.find({ key: 'start-error' }))).toContain('Fix:')
  await ui.unmount()
})

test('on win32 the pane starts dl as bash and the script under the plugin root', async ($, on) => {
  const calls: string[][] = []
  const root = 'C:\\plugins\\dev-loop'
  const bash = 'C:\\Git\\bin\\bash.exe'
  const answer = (argv: string[]): Ran | undefined => argv[0] === bash
    ? { exitCode: 0, stdout: argv[2] === 'status' ? 'w: tasks 1/1' : 'x', stderr: '' }
    : undefined
  seed(on, { text: '' }, [], {
    calls, answer, platform: 'windows',
    hookEnv: { CLAUDE_PLUGIN_ROOT: root }, env: { CLAUDE_CODE_GIT_BASH_PATH: bash },
  })
  const ui = await open($)

  const dl = calls.filter(argv => argv[0] !== 'gh')
  expect(dl.length).toBeGreaterThan(0)
  expect(dl.every(argv => argv[0] === bash && argv[1] === `${root}/bin/dl`)).toBe(true)
  expect(dl).toContainEqual([bash, `${root}/bin/dl`, 'doctor', '--json'])
  expect(JSON.stringify(await ui.drawn())).not.toContain('dl could not start')
  await ui.unmount()
})

test('on win32 with the plugin venv the pane runs its python, never bash', async ($, on) => {
  const calls: string[][] = []
  const runs: Run[] = []
  const data = 'C:\\data\\dev-loop'
  const python = `${data}/venv/Scripts/python.exe`
  seed(on, { text: '' }, [], {
    calls, runs, platform: 'windows', files: [`${data}/venv/.ready`, python],
    hookEnv: { CLAUDE_PLUGIN_ROOT: 'C:\\plugins\\dev-loop', CLAUDE_PLUGIN_DATA: data },
    env: { CLAUDE_CODE_GIT_BASH_PATH: 'C:\\Git\\bin\\bash.exe' },
  })
  const ui = await open($)

  const dl = calls.filter(argv => argv[0] !== 'gh')
  expect(dl.length).toBeGreaterThan(0)
  expect(dl.every(argv => argv[0] === python && argv[1] === '-m' && argv[2] === 'dev_loop'))
    .toBe(true)
  expect(dl).toContainEqual([python, '-m', 'dev_loop', 'doctor', '--json'])
  // Part F (m1): the engine merges this env over the host's; the source is found through it.
  const env = { PYTHONPATH: 'C:\\plugins\\dev-loop/src' }
  const envs = runs.filter(run => run.argv[0] === python).map(run => run.init?.env)
  expect(envs.length).toBe(dl.length)
  expect(envs).toEqual(dl.map(() => env))
  expect(JSON.stringify(await ui.drawn())).not.toContain('dl could not start')
  await ui.unmount()
})

test('on win32 with no venv and no Git Bash path: one banner, and bash is never started',
  async ($, on) => {
    const calls: string[][] = []
    seed(on, { text: '' }, [], {
      calls, platform: 'windows',
      hookEnv: { CLAUDE_PLUGIN_ROOT: 'C:\\plugins\\dev-loop', CLAUDE_PLUGIN_DATA: 'C:\\data' },
      env: { CLAUDE_CODE_GIT_BASH_PATH: undefined },
    })
    const ui = await open($)

    expect(calls.filter(argv => argv[0] !== 'gh')).toEqual([])
    const tree = JSON.stringify(await ui.drawn())
    expect(count(tree, 'dl could not start')).toBe(1)
    expect(tree).toContain('not built')
    expect(JSON.stringify(await ui.find({ key: 'start-error' }))).toContain('dl-bootstrap')
    await ui.unmount()
  })

test('the header says Ready, or how many things are left to set', async ($, on) => {
  const held = { rows: [ROW('dev-loop.yaml', 'red', 'run dl init'), ROW('Python', 'ok')] }
  seed(on, { text: '' }, [], { answer: doctorAnswer(held) })
  const ui = await open($)

  expect(JSON.stringify(await ui.find({ key: 'header' }))).toContain('1 thing to set')
  held.rows = [ROW('Python', 'ok')]
  await ui.press({ key: 'recheck' })
  expect(JSON.stringify(await ui.find({ key: 'header' }))).toContain('Ready')
  await ui.unmount()
})
