// The settings pane's drawing: a header, the start-failure banner, then one card per area. Every
// setting is a keyed row whose help card (settings-help.ts) is revealed while it is hovered.
import type { ElementTable, RenderNode } from 'claude-code'

import { HELP } from './settings-help'
import { startFix } from './settings-run'
import { isComplete, requiredReds } from './settings-setup'
import type { SetupRow, View } from './settings-state'

export const ENDPOINT = 'OTEL_EXPORTER_OTLP_ENDPOINT'
export const ATTRS = 'OTEL_RESOURCE_ATTRIBUTES'
export const HEADERS = 'OTEL_EXPORTER_OTLP_HEADERS'
export const FAST = 'review.fast_track'
export const BRIEFS = 'briefs.enforce'
export const PROVIDER = 'host.provider'
export const GH = 'gh login'
export const TELEMETRY_ROW = 'telemetry'
// Editable leaves of dev-loop.yaml, by card; the sections that are maps are shown, not edited.
export const PROJECT = ['host.org', 'host.project', 'host.repo', 'branches.integration',
  'branches.release']
export const PULLS = ['size.cap', 'size.advise']
export const VERIFY = ['verify.runner', 'verify.affected']
export const SHOWN = ['workers', 'build']

export type Actions = {
  edit: (id: string, text: string) => void
  save: (id: string) => void
  choose: (id: string, value: string) => void
  toggle: () => void
  recheck: () => void
}
export type UI = Pick<ElementTable<'desktop'>, 'Box' | 'Text' | 'Button' | 'Input'>
type Ctx = { ui: UI, v: View, act: Actions }

const CHIP = { ok: 'success', optional: 'warning', red: 'error' } as const

// The header's one-line state: "Ready", or how many required things are left to set.
export function stateLine(v: View): { text: string, color: 'success' | 'warning' | 'error' } {
  if (v.startError) return { text: 'Not started', color: 'error' }
  const reds = requiredReds(v.setup).length
  if (reds > 0) return { text: `${reds} thing${reds === 1 ? '' : 's'} to set`, color: 'warning' }

  return isComplete(v.setup)
    ? { text: 'Ready', color: 'success' }
    : { text: 'Checking', color: 'warning' }
}

export const isChanged = (v: View, id: string): boolean =>
  id in v.drafts && v.drafts[id] !== (v.values[id] ?? '')

function row({ ui: { Box, Text }, v }: Ctx, id: string, control: RenderNode) {
  const help = HELP[id] ?? { label: id, what: '', todo: '', effect: '' }
  const refusal = v.refusals[id]

  return (
    <Box key={`row-${id}`} flexDirection="column">
      <Box flexDirection="row" gap={1}>
        <Box flexDirection="column" width={24}>
          <Text weight="medium">{help.label}</Text>
          <Text dimColor mono size="caption">{id}</Text>
        </Box>
        {control}
      </Box>
      {refusal ? <Text color="error">{refusal}</Text> : null}
      <Box display="none" hover={{ display: 'flex' }} flexDirection="column" marginLeft={2}
        borderStyle="round" borderColor="suggestion" paddingX={1}>
        <Text size="footnote">{`What it is · ${help.what}`}</Text>
        <Text size="footnote">{`What you need to do · ${help.todo}`}</Text>
        <Text size="footnote">{`What changing it does · ${help.effect}`}</Text>
      </Box>
    </Box>
  )
}

// An editable row: the field, then Save while the draft differs, "Saved" just after a save.
function field(c: Ctx, id: string, placeholder?: string) {
  const { Box, Text, Input, Button } = c.ui
  const after = isChanged(c.v, id)
    ? <Button key={`s-${id}`} variant="primary" onPress={() => c.act.save(id)}>Save</Button>
    : c.v.saved === id ? <Text color="success">✓ Saved</Text> : <Text dimColor>Save</Text>

  return row(c, id, (
    <Box flexDirection="row" gap={1} flexGrow={1}>
      <Input key={`f-${id}`} placeholder={placeholder}
        value={c.v.drafts[id] ?? c.v.values[id] ?? ''}
        onInput={text => c.act.edit(id, text)} onSubmit={() => c.act.save(id)} />
      {after}
    </Box>
  ))
}

const shown = (c: Ctx, id: string, text: string) =>
  row(c, id, <c.ui.Text mono>{text}</c.ui.Text>)

function card({ ui: { Box, Text } }: Ctx, title: string, children: (RenderNode | null)[]) {
  return (
    <Box flexDirection="column" borderStyle="round" borderColor="inactive" paddingX={1} gap={1}>
      <Text weight="semibold" size="heading">{title}</Text>
      {children}
    </Box>
  )
}

// Doctor rows as chips: red and amber carry the doctor's own words; green ones sit in one line.
function setupCard(c: Ctx) {
  const { Box, Text, Button } = c.ui
  const line = (r: SetupRow) => r.status === 'optional'
    ? <Text dimColor>{`${r.name}: ${r.detail}`}</Text>
    : <Text color="error">{`${r.name}: ${r.detail} — fix: ${r.fix}`}</Text>
  const chip = (r: SetupRow) => (
    <Box key={`su-${r.name}`} flexDirection="row" gap={1}>
      <Text color={CHIP[r.status]}>●</Text>
      {r.status === 'ok' ? <Text>{r.name}</Text> : line(r)}
    </Box>
  )
  const done = isComplete(c.v.setup)

  return card(c, 'Setup', [
    done ? <Text color="success">Setup complete</Text> : null,
    ...c.v.setup.filter(r => r.status !== 'ok').map(chip),
    <Box flexDirection="row" flexWrap="wrap" columnGap={2}>
      {c.v.setup.filter(r => r.status === 'ok').map(chip)}
    </Box>,
    <Button key="recheck" onPress={() => c.act.recheck()}>Re-check</Button>,
  ])
}

function pullsCard(c: Ctx) {
  const { Box, Text, Button } = c.ui
  const isFast = c.v.values[FAST] === 'true'
  const briefs = c.v.values[BRIEFS] ?? ''

  return card(c, 'Pull requests', [
    ...PULLS.map(id => field(c, id)),
    row(c, FAST, (
      <Box flexDirection="column">
        <Button key="fast-track" variant={isFast ? 'primary' : 'secondary'}
          onPress={() => c.act.choose(FAST, String(!isFast))}>
          {`Fast track: ${isFast ? 'on' : 'off'}`}
        </Button>
        <Text dimColor>one review round; serious findings fixed, the rest recorded as debt</Text>
      </Box>
    )),
    row(c, BRIEFS, (
      <Box flexDirection="row" gap={0}>
        {['warn', 'block'].map(mode => (
          <Button key={`briefs-${mode}`} variant={briefs === mode ? 'primary' : 'secondary'}
            dimColor={briefs !== mode} onPress={() => c.act.choose(BRIEFS, mode)}>
            {mode}
          </Button>
        ))}
      </Box>
    )),
  ])
}

function telemetryCard(c: Ctx) {
  const { Text, Button } = c.ui

  return card(c, 'Telemetry', [
    row(c, TELEMETRY_ROW, (
      <Button key="telemetry" variant={c.v.telemetry ? 'primary' : 'secondary'}
        onPress={() => c.act.toggle()}>
        {`Send telemetry: ${c.v.telemetry ? 'on' : 'off'}`}
      </Button>
    )),
    field(c, ENDPOINT),
    field(c, ATTRS, 'host.name=<machine>,dev_loop.repo=<repo>'),
    row(c, HEADERS, <Text>{`Header present: ${c.v.hasHeader ? 'yes' : 'no'}`}</Text>),
    <Text dimColor>Changes apply to the next Claude Code session.</Text>,
  ])
}

// The parts of a `dl status` line that ask for action; none: the change needs nothing now.
// A verify that is anything but green (red, not_run, free text) needs action: not run is never
// shown as nothing to do.
const ACTION = new RegExp(
  '; (missing: [^;]*|owed: [^;]*|blocked: [^;]*|debt open: [1-9]\\d*|warning: [^;]*)'
    + '|verify: (?!green\\b)[^;]*', 'g')
const SHOWN_MAX = 8

// One line a change that needs action: its name and what it needs (D27: the card
// summarises, the full list is `dl status`). "not run" passes through as it is.
export function liveSummary(live: string): { head: string, lines: string[] } {
  if (live === 'not run') return { head: 'not run', lines: [] }
  const rows = live.split('\n').filter(line => line.trim())
  const asks = rows.flatMap(line => {
    const parts = [...line.matchAll(ACTION)].map(m => (m[1] ?? m[0]).trim())

    const name = /^(.*?): tasks /.exec(line)?.[1] ?? line.split(':')[0]

    return parts.length ? [`${name} — ${parts.join('; ')}`] : []
  })
  const left = asks.length - SHOWN_MAX
  const more = left > 0 ? [`… and ${left} more (dl status)`] : []
  const head = `${rows.length} change${rows.length === 1 ? '' : 's'} · ${asks.length} need action`

  return { head, lines: [...asks.slice(0, SHOWN_MAX), ...more] }
}

// The plugin's name and version, and the one-line state on the right.
function header({ ui: { Box, Text }, v }: Ctx) {
  const state = stateLine(v)

  return (
    <Box key="header" flexDirection="row" justifyContent="space-between">
      <Text>
        <Text weight="bold">dev-loop</Text>
        {v.version ? <Text dimColor mono>{` ${v.version}`}</Text> : null}
      </Text>
      <Text color={state.color}>{`● ${state.text}`}</Text>
    </Box>
  )
}

// One banner when dl could not start: the reason and the fix, never repeated per row.
function banner({ ui: { Box, Text }, v }: Ctx) {
  if (!v.startError) return null

  return (
    <Box key="start-error" flexDirection="column" borderStyle="round" borderColor="error"
      paddingX={1}>
      <Text color="error" weight="semibold">dl could not start</Text>
      <Text>{v.startError}</Text>
      <Text>{`Fix: ${startFix(v.platform)}`}</Text>
    </Box>
  )
}

export function drawPane(ui: UI, v: View, act: Actions) {
  const { Box, Text } = ui
  const c: Ctx = { ui, v, act }
  const provider = v.values[PROVIDER] ?? ''

  const live = liveSummary(v.live)

  return (
    <Box flexDirection="column" gap={1} paddingX={1}>
      {header(c)}
      {banner(c)}
      {v.note ? <Text dimColor>{v.note}</Text> : null}
      {setupCard(c)}
      {card(c, 'Project', [
        shown(c, PROVIDER, `${PROVIDER}: ${provider} (read-only)`),
        GH in v.values ? shown(c, GH, `${GH}: ${v.values[GH]}`) : null,
        ...PROJECT.map(id => field(c, id)),
        ...SHOWN.map(id => shown(c, id, v.values[id] || '(none)')),
      ])}
      {pullsCard(c)}
      {card(c, 'Verify', VERIFY.map(id => field(c, id)))}
      {telemetryCard(c)}
      {card(c, 'Live status', [
        <Text>{live.head}</Text>,
        ...live.lines.map(line => <Text mono color="warning">{line}</Text>),
      ])}
    </Box>
  )
}
