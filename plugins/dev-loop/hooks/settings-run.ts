import type { EngineInterface } from 'claude-code'

// How the settings pane starts `dl`. On posix the plugin's bin folder puts the `bin/dl` script on
// PATH by name. Windows cannot start a file with no extension, and a bare `bash` there is WSL's
// (System32) or none, since Git for Windows puts only Git\cmd on PATH. So on win32 the pane runs
// what bin/dl.cmd runs, the plugin venv's python on the source, else the bash that
// CLAUDE_CODE_GIT_BASH_PATH names, else nothing: the banner says how to build the environment.
// Always an argv, never a shell string, so no config value a row sends can be read as a command.
export type Launch = { argv: string[], env: Record<string, string> }

export const NOT_BUILT = 'the dev-loop plugin environment is not built,'
  + ' and CLAUDE_CODE_GIT_BASH_PATH is not set'

// The engine's `platform` names (`$.session.info()`); only `windows` changes the launch.
// `python`: the ready venv's python.exe; `bash`: CLAUDE_CODE_GIT_BASH_PATH.
export function dlLaunch(
  platform: string | undefined, root: string, python?: string, bash?: string,
): Launch | undefined {
  const base = root.replace(/[\\/]+$/, '')
  if (platform !== 'windows' || base === '') return { argv: ['dl'], env: {} }
  if (python) return { argv: [python, '-m', 'dev_loop'], env: { PYTHONPATH: `${base}/src` } }

  return bash ? { argv: [bash, `${base}/bin/dl`], env: {} } : undefined
}

// The venv's python.exe once dl-bootstrap finished it (`.ready`), as bin/dl.cmd checks.
export async function venvPython($: EngineInterface, data: string): Promise<string | undefined> {
  if (!data) return undefined
  const venv = `${data.replace(/[\\/]+$/, '')}/venv`
  const python = `${venv}/Scripts/python.exe`
  const has = (path: string) => $.fs.exists(path).catch(() => false)

  return await has(`${venv}/.ready`) && await has(python) ? python : undefined
}

// What the start-failure banner tells the person to do.
export function startFix(platform: string | undefined): string {
  return platform === 'windows'
    ? 'Build the plugin environment: start a new Claude Code session (it runs bin/dl-bootstrap)'
      + ' or run bin/dl-bootstrap from Git Bash; or set CLAUDE_CODE_GIT_BASH_PATH to Git Bash\'s'
      + ' bash.exe. Then press Re-check.'
    : 'Reinstall or re-enable the dev-loop plugin so its bin folder is on PATH,'
      + ' then press Re-check.'
}
