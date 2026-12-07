import { expect, test } from 'claude-code/testing'
import {
  PANE, SECRET, TELEMETRY_KEYS, ROW, START, doctorAnswer, open, seed, v02,
} from './settings-seed'

test('the pane shows project values and the live status, not run included', async ($, on) => {
  seed(on, { text: '' }, [])
  const ui = await open($)

  expect((await ui.find({ key: 'f-size.cap' }))?.props.value).toBe('value-of-size.cap')
  expect(JSON.stringify(await ui.drawn())).toContain('verify: not run')
  await ui.unmount()
})

test('the toggle writes exactly the five keys and off removes them', async ($, on) => {
  const file = { text: JSON.stringify({ permissions: { allow: [] }, env: { KEEP: 'x' } }) }
  const writes: string[] = []
  seed(on, file, writes)
  const ui = await open($)

  await ui.press({ key: 'telemetry' })
  const onEnv = JSON.parse(writes[0] ?? '').env
  expect(Object.keys(onEnv).sort()).toEqual([...TELEMETRY_KEYS, 'KEEP'].sort())
  expect(onEnv.OTEL_EXPORTER_OTLP_PROTOCOL).toBe('http/protobuf')
  expect(JSON.parse(writes[0] ?? '').permissions).toEqual({ allow: [] })

  await ui.press({ key: 'telemetry' })
  expect(JSON.parse(file.text).env).toEqual({ KEEP: 'x' })
  await ui.unmount()
})

test('the endpoint is written, and the header value is never drawn', async ($, on) => {
  const file = { text: '' }
  seed(on, file, [])
  const ui = await open($)

  await ui.input({ key: 'f-OTEL_EXPORTER_OTLP_ENDPOINT', text: 'https://otlp.example/v1', kind: 'change' })
  await ui.press({ key: 's-OTEL_EXPORTER_OTLP_ENDPOINT' })
  expect(JSON.parse(file.text).env.OTEL_EXPORTER_OTLP_ENDPOINT).toBe('https://otlp.example/v1')
  expect(file.text).not.toContain(SECRET)
  const tree = JSON.stringify(await ui.drawn())
  expect(tree).toContain('Header present: yes')
  expect(tree).not.toContain('secret-value')
  await ui.unmount()
})

test('a refused value shows the refusal line and keeps the draft', async ($, on) => {
  seed(on, { text: '' }, [])
  const ui = await open($)

  await ui.input({ key: 'f-size.cap', text: '5', kind: 'change' })
  await ui.press({ key: 's-size.cap' })
  expect(JSON.stringify(await ui.drawn())).toContain('size.cap: a whole number in 50..1000')
  expect((await ui.find({ key: 'f-size.cap' }))?.props.value).toBe('5')
  await ui.unmount()
})


test('the fast-track toggle writes review.fast_track through dl config set', async ($, on) => {
  const calls: string[][] = []
  const config = { 'review.fast_track': 'false' }
  seed(on, { text: '' }, [], { calls, answer: argv => v02(argv, config) })
  const ui = await open($)

  expect(JSON.stringify(await ui.drawn()))
    .toContain('one review round; serious findings fixed, the rest recorded as debt')
  await ui.press({ key: 'fast-track' })
  expect(calls).toContainEqual(['dl', 'config', 'set', 'review.fast_track', 'true'])
  expect(JSON.stringify(await ui.drawn())).toContain('Fast track: on')
  await ui.press({ key: 'fast-track' })
  expect(calls).toContainEqual(['dl', 'config', 'set', 'review.fast_track', 'false'])
  await ui.unmount()
})

test('the briefs choice writes briefs.enforce', async ($, on) => {
  const calls: string[][] = []
  const config = { 'briefs.enforce': 'warn' }
  seed(on, { text: '' }, [], { calls, answer: argv => v02(argv, config) })
  const ui = await open($)

  await ui.press({ key: 'briefs-block' })
  expect(calls).toContainEqual(['dl', 'config', 'set', 'briefs.enforce', 'block'])
  expect(config['briefs.enforce']).toBe('block')
  await ui.press({ key: 'briefs-warn' })
  expect(calls).toContainEqual(['dl', 'config', 'set', 'briefs.enforce', 'warn'])
  await ui.unmount()
})

test('the github host row shows gh login presence and no token text', async ($, on) => {
  const config = { 'host.provider': 'github' }
  seed(on, { text: '' }, [], { answer: argv => v02(argv, config) })
  const ui = await open($)

  const tree = JSON.stringify(await ui.drawn())
  expect(tree).toContain('host.provider: github')
  expect(tree).toContain('gh login: present')
  expect(tree).not.toContain('secret-value')
  expect(tree).not.toContain('Token')
  await ui.unmount()
})

// D27: the card summarises; a change with no debt is no longer listed (was: every
// change's debt line, `beta debt open: 0` included). The full list is `dl status`.
test('the live section names the open debt of a change that has some', async ($, on) => {
  seed(on, { text: '' }, [], { answer: argv => v02(argv, {}) })
  const ui = await open($)

  const tree = JSON.stringify(await ui.drawn())
  expect(tree).toContain('alpha — verify: not run; debt open: 3')
  expect(tree).toContain('2 changes · 1 need action')
  expect(tree).not.toContain('beta —')
  await ui.unmount()
})

test('the Setup section shows red fixes, greys optional, reports complete', async ($, on) => {
  const held = { rows: [ROW('dev-loop.yaml', 'red', 'run dl init'), ROW('telemetry', 'optional')] }
  seed(on, { text: '' }, [], { answer: doctorAnswer(held) })
  const ui = await open($)

  const tree = JSON.stringify(await ui.drawn())
  // The red row is a plain line carrying its fix; the optional row is a greyed (dimColor) line.
  expect(tree).toContain('"children":["dev-loop.yaml: dev-loop.yaml-detail — fix: run dl init"]')
  expect(tree).toContain('"props":{"dimColor":true},"children":["telemetry: telemetry-detail"]')
  expect(tree).not.toContain('Setup complete')

  held.rows = [ROW('telemetry', 'optional')] // the gap is fixed; no required row is red
  await ui.press({ key: 'recheck' })
  expect(JSON.stringify(await ui.drawn())).toContain('Setup complete')
  await ui.unmount()
})

test('the pane auto-opens at session.start when a required row is red', async ($, on) => {
  const opens: unknown[] = []
  const held = { rows: [ROW('dev-loop.yaml', 'red')] }
  seed(on, { text: '' }, [], { answer: doctorAnswer(held), opens })

  await $.session.start(START)
  expect(opens.length).toBeGreaterThan(0)
})

test('the pane does not auto-open when only optional rows are not ok', async ($, on) => {
  const opens: unknown[] = []
  const rows = [ROW('Python', 'ok'), ROW('telemetry', 'optional')]
  seed(on, { text: '' }, [], { answer: doctorAnswer({ rows }), opens })

  await $.session.start(START)
  expect(opens.length).toBe(0)
})

test('a dl init Bash call reopens the pane only when its set of reds changes', async ($, on) => {
  const opens: unknown[] = []
  const held = { rows: [ROW('dev-loop.yaml', 'red'), ROW('rules imported', 'red')] }
  seed(on, { text: '' }, [], { answer: doctorAnswer(held), opens })

  await $.session.start(START) // opens once on the two reds
  const afterStart = opens.length
  expect(afterStart).toBeGreaterThan(0)

  await $.tool.call({ tool: 'Bash', command: 'dl init', tool_use_id: 't1' }) // same reds
  expect(opens.length).toBe(afterStart) // unchanged set: no reopen

  held.rows = [ROW('dev-loop.yaml', 'red')] // one red fixed; the set changed
  await $.tool.call({ tool: 'Bash', command: 'dl init', tool_use_id: 't2' })
  expect(opens.length).toBeGreaterThan(afterStart) // reopened on the changed set
})


test('one dl start reads every row, and the rows still show each value', async ($, on) => {
  const calls: string[][] = []
  seed(on, { text: '' }, [], { calls })
  const ui = await open($)

  expect(calls.filter(argv => argv[2] === 'get').length).toBe(1)
  expect(calls.find(argv => argv[2] === 'get')?.[3]).toBe('--json')
  expect((await ui.find({ key: 'f-size.cap' }))?.props.value).toBe('value-of-size.cap')
  await ui.unmount()
})


// 0.4.31 review 2: each row shows what a lone `config get` printed, refusals and failures too.
const json = (rows: object) => ({ exitCode: 0, stdout: JSON.stringify(rows), stderr: '' })
const asJson = (answer: (argv: string[]) => object | undefined) =>
  (argv: string[]) => (argv.includes('--json') ? answer(argv) as any : undefined)

test('a refused key shows its refusal line and an empty value shows empty', async ($, on) => {
  seed(on, { text: '' }, [], {
    answer: asJson(() => json({
      'size.cap': { error: 'size.cap: unknown key' }, 'size.advise': { value: '' },
    })),
  })
  const ui = await open($)

  expect((await ui.find({ key: 'f-size.cap' }))?.props.value)
    .toBe('dev-loop config: size.cap: unknown key')
  expect((await ui.find({ key: 'f-size.advise' }))?.props.value).toBe('')
  await ui.unmount()
})

test('a whole-call failure shows its stderr on every row', async ($, on) => {
  const bad = 'dev-loop config: dev-loop.yaml: bad YAML at line 3'
  seed(on, { text: '' }, [], {
    answer: asJson(() => ({ exitCode: 1, stdout: '', stderr: bad })),
  })
  const ui = await open($)

  expect((await ui.find({ key: 'f-size.cap' }))?.props.value).toBe(bad)
  await ui.unmount()
})


test('an answer that is no JSON says so on each row, never blank', async ($, on) => {
  seed(on, { text: '' }, [], {
    answer: argv => (argv.includes('--json') ? { exitCode: 0, stdout: 'x', stderr: '' } : undefined),
  })
  const ui = await open($)

  expect((await ui.find({ key: 'f-size.cap' }))?.props.value)
    .toBe("could not read dl's answer (dl config get --json); press Re-check")
  await ui.unmount()
})


test('the live card summarises: a count, what needs action, at most eight lines', async ($, on) => {
  const quiet = Array.from({ length: 20 }, (_, i) => `q${i}: tasks 1/1; verify: green; done`)
  const loud = Array.from({ length: 10 }, (_, i) =>
    `l${i}: tasks 1/1; verify: green; no round; debt open: 0; missing: a skills line`)
  const status = [...quiet, ...loud].join('\n')
  seed(on, { text: '' }, [], {
    answer: argv => (argv[1] === 'status' ? { exitCode: 0, stdout: status, stderr: '' } : undefined),
  })
  const ui = await open($)

  const tree = JSON.stringify(await ui.drawn())
  expect(tree).toContain('30 changes · 10 need action')
  expect(tree).toContain('l0 — missing: a skills line')
  expect(tree).toContain('… and 2 more (dl status)')
  expect(tree).not.toContain('q0')
  expect(tree).not.toContain('l9 —')
  await ui.unmount()
})


test('an unreadable answer keeps what dl said on stderr', async ($, on) => {
  seed(on, { text: '' }, [], {
    answer: argv => (argv.includes('--json')
      ? { exitCode: 0, stdout: 'x', stderr: 'dev-loop config: a warning' } : undefined),
  })
  const ui = await open($)

  expect((await ui.find({ key: 'f-size.cap' }))?.props.value).toBe(
    "could not read dl's answer (dl config get --json); press Re-check: dev-loop config: a warning")
  await ui.unmount()
})


test('a verify not run, recorded or free text, and a warning always need action', async ($, on) => {
  const status = [
    'a: tasks 1/3; verify: not_run; no round; follow-ups open: 0; debt open: 0',
    'b: tasks 1/3; verify: failed: guards; no round; follow-ups open: 0; debt open: 0',
    'c: tasks 1/1; verify: green; no round; follow-ups open: 0; debt open: 0; done',
    'd:e: tasks 0/0; verify: green; no round; debt open: 0; warning: no records.jsonl',
  ].join('\n')
  seed(on, { text: '' }, [], {
    answer: argv => (argv[1] === 'status' ? { exitCode: 0, stdout: status, stderr: '' } : undefined),
  })
  const ui = await open($)

  const tree = JSON.stringify(await ui.drawn())
  expect(tree).toContain('4 changes · 3 need action')
  expect(tree).toContain('a — verify: not_run')
  expect(tree).toContain('b — verify: failed: guards')
  expect(tree).toContain('d:e — warning: no records.jsonl')
  expect(tree).not.toContain('c —')
  await ui.unmount()
})
