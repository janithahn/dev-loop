import { expect, test } from 'claude-code/testing'

import { dlLaunch, startFix } from './settings-run'

const ROOT = 'C:\\claude\\plugins\\dev-loop'
const BASH = 'C:\\Program Files\\Git\\bin\\bash.exe'
const PY = 'C:\\data\\dev-loop/venv/Scripts/python.exe'

test('posix runs dl by name, as the plugin bin on PATH starts it', () => {
  for (const platform of ['linux', 'macos', 'wsl', 'unknown', undefined]) {
    expect(dlLaunch(platform, ROOT, PY, BASH)).toEqual({ argv: ['dl'], env: {} })
  }
})

test('win32 with the plugin venv runs its python on the source, as bin/dl.cmd does', () => {
  const run = { argv: [PY, '-m', 'dev_loop'], env: { PYTHONPATH: `${ROOT}/src` } }
  expect(dlLaunch('windows', ROOT, PY, BASH)).toEqual(run)
  expect(dlLaunch('windows', `${ROOT}\\`, PY, undefined)).toEqual(run)
})

test('win32 with no venv runs the script through the named bash, by argv and never a shell', () => {
  expect(dlLaunch('windows', ROOT, undefined, BASH))
    .toEqual({ argv: [BASH, `${ROOT}/bin/dl`], env: {} })
  const argv = dlLaunch('windows', ROOT, undefined, BASH)?.argv ?? []
  expect(argv[0]).not.toBe('dl')
  expect(argv.some(arg => /^(cmd(\.exe)?|\/c|powershell(\.exe)?)$/i.test(arg))).toBe(false)
})

test('win32 with no venv and no CLAUDE_CODE_GIT_BASH_PATH starts nothing, never bare bash', () => {
  expect(dlLaunch('windows', ROOT, undefined, undefined)).toBeUndefined()
  expect(dlLaunch('windows', ROOT, undefined, '')).toBeUndefined()
})

test('win32 with no plugin root falls back to the bare name; the banner explains it', () => {
  expect(dlLaunch('windows', '', PY, BASH)).toEqual({ argv: ['dl'], env: {} })
})

test('the start fix says how to build the environment on win32, the plugin bin elsewhere', () => {
  expect(startFix('windows')).toContain('CLAUDE_CODE_GIT_BASH_PATH')
  expect(startFix('windows')).toContain('dl-bootstrap')
  expect(startFix('linux')).toContain('Re-check')
  expect(startFix('linux')).not.toContain('Git Bash')
})
