// The contract for the settings pane's stored view. It must stay self-contained: the plugin
// manifest names it as `types`, and that file may not import. So the Setup row shape lives here
// and settings-setup.ts imports it back.
export type SetupStatus = 'ok' | 'red' | 'optional'

export type SetupRow = {
  name: string
  status: SetupStatus
  detail: string
  fix: string
}

export type View = {
  values: Record<string, string>
  drafts: Record<string, string>
  live: string
  note: string
  telemetry: boolean
  hasHeader: boolean
  setup: SetupRow[]
  openedSig: string
  // The row last saved (drawn as "Saved" until the next edit or tick); '' for none.
  saved: string
  // A refused row's refusal line, by row id, drawn in red under that row.
  refusals: Record<string, string>
  // Why dl could not start, drawn once as the banner; '' when it started.
  startError: string
  // The engine's platform name, for the banner's fix; and `dl --version`'s version.
  platform: string
  version: string
}

declare module 'claude-code' {
  interface PluginState {
    'dev-loop': { settings: Shaped<View> }
  }
}
