// Test support for the settings pane's tests: the engine beneath, as each test seeds it.
export const PANE = {
  plugin: 'dev-loop',
  component: 'Pane',
  requestId: 'dev-loop-settings',
  surface: 'terminal',
  props: {
    title: 'dev-loop',
    isFocused: false,
    bodyColumns: 100,
    placement: 'dock',
    scroll: { offset: 0, bodyRows: 40 },
    view: {},
  },
} as const

export const SECRET = 'Authorization=Bearer-secret-value'
export const TELEMETRY_KEYS = [
  'CLAUDE_CODE_ENABLE_TELEMETRY',
  'DEV_LOOP_TELEMETRY',
  'OTEL_METRICS_EXPORTER',
  'OTEL_LOGS_EXPORTER',
  'OTEL_EXPORTER_OTLP_PROTOCOL',
]

export type Ran = { exitCode: number, stdout: string, stderr: string }
export type Run = { argv: string[], init?: { env?: Record<string, string> } }
// What a test adds: every argv run is kept, an answer may replace the default one, and opens are
// counted so a test can prove the pane did (or did not) auto-open.
export interface Extra {
  calls?: string[][]
  // Every run's argv and the options passed beside it (`init`), in call order.
  runs?: Run[]
  answer?: (argv: string[]) => Ran | undefined
  opens?: unknown[]
  // Where the engine says it runs, the plugin env it hands a child, and env values by name.
  platform?: string
  hookEnv?: Record<string, string>
  // A name present with `undefined` is unset; a name absent reads as a set secret.
  env?: Record<string, string | undefined>
  // The paths `fs.exists` finds: the plugin venv on win32.
  files?: string[]
  // Set: every dl run is refused as a command that cannot start, with this reason.
  failDl?: string
}

// The engine beneath: dl answers a value per key, the settings file is one string.
export function seed(on: any, file: { text: string }, writes: string[], extra: Extra = {}) {
  // One `config get --json k...` is answered from each key's own `config get k` answer.
  const one = (argv: string[]): Ran => extra.answer?.(argv) ?? (argv[1] === 'status'
    ? { exitCode: 0, stdout: 'chg: tasks 1/2; verify: not run', stderr: '' }
    : argv[2] === 'set'
      ? { exitCode: 1, stderr: 'dev-loop config: size.cap: a whole number in 50..1000', stdout: '' }
      : { exitCode: 0, stdout: `value-of-${argv[3]}`, stderr: '' })
  // `at`: where `get` sits in the argv (plain `dl`, or the win32 python and bash launches).
  const batch = (argv: string[], at: number): Ran => {
    const answers = argv.slice(at + 2).map(key => {
      const ran = one([...argv.slice(0, at + 1), key])
      const prefix = 'dev-loop config: '
      const error = ran.stderr.trim()

      return [key, ran.exitCode
        ? { error: error.startsWith(prefix) ? error.slice(prefix.length) : error }
        : { value: ran.stdout.trim() }]
    })

    return { exitCode: 0, stdout: JSON.stringify(Object.fromEntries(answers)), stderr: '' }
  }
  on('process.run', (_: unknown, e: { argv: string[], init?: Run['init'] }) => {
    extra.calls?.push(e.argv)
    extra.runs?.push({ argv: e.argv, init: e.init })
    if (extra.failDl && e.argv[0] !== 'gh') return { deny: extra.failDl }
    // A test's own answer sees the `--json` call first, so it can refuse or fail it whole.
    const at = e.argv.indexOf('get')
    if (at >= 0 && e.argv[at + 1] === '--json') {
      return { value: extra.answer?.(e.argv) ?? batch(e.argv, at) }
    }

    return { value: one(e.argv) }
  })
  on('fs.read', () => ({ value: file.text }))
  on('fs.write', (_: unknown, e: { text: string }) => {
    file.text = e.text
    writes.push(e.text)

    return { value: undefined }
  })
  on('env.get', (_: unknown, e: { name: string }) => ({
    value: extra.env && e.name in extra.env ? extra.env[e.name] : SECRET,
  }))
  // A test's `C:\...` path reaches the hook under the test's cwd on a posix host.
  on('fs.exists', (_: unknown, e: { path: string }) =>
    ({ value: !!extra.files?.some(f => e.path === f || e.path.endsWith(`/${f}`)) }))
  on('session.info', () => ({ value: { platform: extra.platform ?? 'linux', isHosted: false } }))
  on('process.hookEnv', () => ({ value: extra.hookEnv ?? {} }))
  on('clock.every', () => ({ value: { cancel() {} } }))
  on('command.register', () => ({ value: { command: 'dev-loop-settings' } }))
  on('ui.open', (_: unknown, e: unknown) => (extra.opens?.push(e), { value: { isPlaced: true } }))
  on('session.start', (_: unknown, e: { cwd: string }) => ({ cwd: e.cwd }))
  on('tool.call', (_: unknown, e: { command?: string }) => ({ result: { stdout: e.command ?? '' } }))
}

// Rows a controlled `dl doctor --json` returns; a mutable holder lets Re-check change them.
export const ROW = (name: string, status: string, fix = ''): object =>
  ({ name, status, detail: `${name}-detail`, fix })
export const doctorAnswer = (held: { rows: object[] }) => (argv: string[]): Ran | undefined =>
  argv[1] === 'doctor' && argv[2] === '--json'
    ? { exitCode: 0, stdout: JSON.stringify(held.rows), stderr: '' }
    : undefined
export const START = { cwd: '/', surface: 'terminal', isInteractive: true } as const

export async function open($: any) {
  await $.session.start({ cwd: '/', surface: 'terminal', isInteractive: true })
  await $.command.run({ command: 'dev-loop-settings' })

  return $.ui.mount(PANE)
}

export const ok = (stdout: string): Ran => ({ exitCode: 0, stdout, stderr: '' })
// The v0.2 keys as dl answers them; `set` succeeds so the saved value is the one read back.
export function v02(argv: string[], config: Record<string, string>): Ran | undefined {
  if (argv[0] === 'gh') return { exitCode: 0, stdout: `Token: ${SECRET}`, stderr: SECRET }
  if (argv[1] === 'status') {
    return ok('alpha: tasks 1/2; verify: not run; debt open: 3\nbeta: tasks 2/2; debt open: 0')
  }
  if (argv[2] === 'set') {
    config[argv[3] ?? ''] = argv[4] ?? ''

    return ok('')
  }
  if (argv[2] === 'get' && (argv[3] ?? '') in config) return ok(config[argv[3] ?? ''] ?? '')

  return undefined
}
