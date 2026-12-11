/** Study plan, above the individual runs on Protocols & Run Control.
 *
 * A study states what a set of runs answers before they are recorded: the research question, the compared groups with
 * their capillaries and coating batch, the reuse cycles that count, the planned hold, the time-zero rule and the evidence
 * each outcome needs. A new run joins one group and keeps the plan as it is then; a run outside any study is exploratory. */
import { useEffect, useState } from 'react';
import {
  ActionIcon, Alert, Badge, Button, Card, Group, MultiSelect, NativeSelect, NumberInput, Select, Stack, TagsInput, Text, TextInput, Textarea, Title,
} from '@mantine/core';
import { IconAlertTriangle, IconPlus, IconTrash } from '@tabler/icons-react';
import { get, postChecked } from '../../utils/api';
import { useAuth } from '../../hooks/auth';
import type { EvidenceKind, RunStudy, Study, StudyList, StudyPlan, TimeZeroRule } from '../../types/study';

export interface StudyChoice { id: string; group: string | null }

const TZ_SHORT: Record<TimeZeroRule, string> = {
  stability_zone_entry: 'entry into the hydrate stability zone', step_start: 'start of step', run_start: 'run start',
};
const EV_SHORT: Record<EvidenceKind, string> = {
  raman_spectra: 'Raman spectra', microscope_images: 'microscope images', temperature_record: 'temperature record',
  pressure_record: 'reactor pressure record',
};

export function PlanSummary({ plan, factors, runsPerGroup, group }: {
  plan: StudyPlan; factors?: Record<string, string>; runsPerGroup?: Record<string, number>; group?: string | null;
}) {
  const rc = plan.reuse_cycles;
  return (
    <Stack gap={4} data-testid="study-plan-summary">
      <Text size="sm" fs="italic" data-testid="study-question">{plan.research_question}</Text>
      <Text size="xs">
        <b>Compared:</b> {factors?.[plan.comparison.factor] ?? plan.comparison.factor}
        {plan.comparison.held_constant ? ` · held constant: ${plan.comparison.held_constant}` : ''}
      </Text>
      <Group gap={6}>
        {plan.comparison.groups.map((g) => (
          <Badge key={g.label} variant={g.label === group ? 'filled' : 'light'} color="indigo" data-testid={`study-group-${g.label}`}>
            {g.label}{g.coating_batch ? ` · batch ${g.coating_batch}` : ''}{g.capillary_ids.length ? ` · ${g.capillary_ids.join(', ')}` : ''}
            {runsPerGroup ? ` · ${runsPerGroup[g.label] ?? 0} run${(runsPerGroup[g.label] ?? 0) === 1 ? '' : 's'}` : ''}
          </Badge>
        ))}
      </Group>
      <Text size="xs">
        <b>Reuse cycles:</b> {rc.max != null ? `${rc.min}–${rc.max}` : `${rc.min} or later`} · <b>Planned hold:</b> {plan.planned_hold_min} min ·{' '}
        <b>Time zero:</b> {TZ_SHORT[plan.time_zero.rule]}{plan.time_zero.rule === 'step_start' ? ` ${plan.time_zero.step_id}` : ''}
      </Text>
      {plan.outcomes.map((o) => (
        <Text size="xs" key={o.name}><b>{o.name}</b> needs: {o.evidence.map((e) => EV_SHORT[e]).join(', ')}</Text>
      ))}
    </Stack>
  );
}

/** The plan a run was created under (read only). */
export function RunStudyCard({ study }: { study: RunStudy | null | undefined }) {
  return (
    <Card withBorder aria-labelledby="h-study" data-testid="run-study">
      <Title order={4} id="h-study" mb="xs">Study plan</Title>
      {study ? (
        <Stack gap={6}>
          <Group gap="xs">
            <Text fw={600} size="sm">{study.plan.title}</Text>
            <Badge variant="light">{study.id} · plan revision {study.revision}</Badge>
            <Badge color="indigo" data-testid="run-study-group">group: {study.group}</Badge>
          </Group>
          <PlanSummary plan={study.plan} group={study.group} />
          <Text size="xs" c="dimmed">This is the plan as it was when the run was created; later revisions of the study do not change it.</Text>
        </Stack>
      ) : (
        <Text size="sm" c="dimmed" data-testid="run-study-none">
          Exploratory run: not part of a study plan. It is recorded normally but is not used in quantitative comparisons.
        </Text>
      )}
    </Card>
  );
}

/** Choose the study and group a new run joins, or create a study. */
export function StudyPlanCard({ value, onChange }: { value: StudyChoice | null; onChange: (v: StudyChoice | null) => void }) {
  const { canWrite } = useAuth();
  const [list, setList] = useState<StudyList | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [adding, setAdding] = useState(false);
  const load = () => get<StudyList>('/api/studies')
    .then((d) => {
      if (!Array.isArray(d?.studies)) throw new Error('unexpected reply from the server');
      setList(d); setError(null);
    })
    .catch((e: Error) => setError(e.message));
  useEffect(() => { void load(); }, []);

  const open = (list?.studies ?? []).filter((s) => !s.closed_utc);
  const study = list?.studies.find((s) => s.id === value?.id) ?? null;
  return (
    <Card withBorder aria-labelledby="h-study" data-testid="study-plan">
      <Group justify="space-between" mb="xs">
        <Title order={4} id="h-study">Study plan</Title>
        {!adding && canWrite && <Button size="compact-xs" variant="subtle" leftSection={<IconPlus size={12} />} onClick={() => setAdding(true)} data-testid="study-new">New study</Button>}
      </Group>
      {adding && list ? (
        <StudyForm list={list} onCancel={() => setAdding(false)}
          onSaved={(s) => { setAdding(false); void load(); onChange({ id: s.id, group: s.comparison.groups[0]?.label ?? null }); }} />
      ) : (
        <Stack gap="xs">
          <Group grow align="flex-end">
            <NativeSelect label="Study this run belongs to" data-testid="study-select"
              data={[{ value: '', label: 'None: exploratory run' }, ...open.map((s) => ({ value: s.id, label: `${s.id}: ${s.title}` }))]}
              value={value?.id ?? ''} onChange={(e) => {
                const s = open.find((x) => x.id === e.currentTarget.value);
                onChange(s ? { id: s.id, group: s.comparison.groups[0]?.label ?? null } : null);
              }} />
            {study && (
              <NativeSelect label="Group" data-testid="study-group-select"
                data={study.comparison.groups.map((g) => ({ value: g.label, label: `${g.label} (${study.runs_per_group[g.label] ?? 0} so far)` }))}
                value={value?.group ?? ''} onChange={(e) => onChange({ id: study.id, group: e.currentTarget.value })} />
            )}
          </Group>
          {study ? (
            <>
              <Group gap="xs"><Text fw={600} size="sm">{study.title}</Text><Badge variant="light">plan revision {study.revision}</Badge></Group>
              <PlanSummary plan={study} factors={list?.factors} runsPerGroup={study.runs_per_group} group={value?.group} />
            </>
          ) : (
            <Text size="xs" c="dimmed" data-testid="study-none-note">
              Without a study the run is exploratory: it can be recorded, but it is never ready for quantitative analysis.
            </Text>
          )}
        </Stack>
      )}
      {error && <Alert mt="xs" color="red" variant="light" p="xs" icon={<IconAlertTriangle size={14} />}><Text size="xs">Studies: {error}</Text></Alert>}
    </Card>
  );
}

interface Draft {
  id: string; title: string; question: string; factor: string; held: string;
  groups: { label: string; capillary_ids: string[]; coating_batch: string }[];
  cycMin: number | ''; cycMax: number | ''; hold: number | ''; rule: TimeZeroRule; step: string;
  outcomes: { name: string; evidence: string[] }[];
}

function StudyForm({ list, onSaved, onCancel }: { list: StudyList; onSaved: (s: Study) => void; onCancel: () => void }) {
  const [d, setD] = useState<Draft>({
    id: '', title: '', question: '', factor: 'coating', held: '',
    groups: [{ label: '', capillary_ids: [], coating_batch: '' }, { label: '', capillary_ids: [], coating_batch: '' }],
    cycMin: 1, cycMax: '', hold: '', rule: 'stability_zone_entry', step: '',
    outcomes: [{ name: 'hydrate onset', evidence: ['raman_spectra', 'temperature_record'] }],
  });
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const set = (p: Partial<Draft>) => setD({ ...d, ...p });
  const setGroup = (i: number, p: Partial<Draft['groups'][number]>) => set({ groups: d.groups.map((g, n) => (n === i ? { ...g, ...p } : g)) });
  const setOutcome = (i: number, p: Partial<Draft['outcomes'][number]>) => set({ outcomes: d.outcomes.map((o, n) => (n === i ? { ...o, ...p } : o)) });
  const save = async () => {
    setSaving(true); setError(null);
    try {
      const r = await postChecked<{ study: Study }>('/api/studies', {
        id: d.id.trim(), title: d.title, research_question: d.question,
        comparison: { factor: d.factor, held_constant: d.held, groups: d.groups.filter((g) => g.label.trim()) },
        reuse_cycles: { min: d.cycMin === '' ? 1 : d.cycMin, max: d.cycMax === '' ? null : d.cycMax },
        planned_hold_min: d.hold, time_zero: { rule: d.rule, step_id: d.rule === 'step_start' ? d.step : null },
        outcomes: d.outcomes.filter((o) => o.name.trim()),
      });
      onSaved(r.study);
    } catch (e) { setError((e as Error).message); }
    setSaving(false);
  };
  const evidenceOptions = Object.entries(list.evidence_kinds).map(([value, label]) => ({ value, label }));
  return (
    <Stack gap="xs" data-testid="study-form">
      <Group grow align="flex-start">
        <TextInput size="xs" label="Study ID" required value={d.id} onChange={(e) => set({ id: e.currentTarget.value })} placeholder="e.g. SBA15-vs-glass" data-testid="study-id" />
        <TextInput size="xs" label="Title" required value={d.title} onChange={(e) => set({ title: e.currentTarget.value })} data-testid="study-title" />
      </Group>
      <Textarea size="xs" label="Research question" required autosize minRows={2} value={d.question} data-testid="study-question-input"
        onChange={(e) => set({ question: e.currentTarget.value })} placeholder="e.g. Is the induction time in SBA-15-coated capillaries shorter than in bare glass at 3 K subcooling?" />
      <Group grow align="flex-start">
        <Select size="xs" label="Compared factor" allowDeselect={false} value={d.factor} onChange={(v) => v && set({ factor: v })}
          data={Object.entries(list.factors).map(([value, label]) => ({ value, label }))} />
        <TextInput size="xs" label="Held constant" value={d.held} onChange={(e) => set({ held: e.currentTarget.value })} placeholder="e.g. CO₂, 26.5 bar abs, 3 K subcooling" />
      </Group>
      <Text size="xs" fw={600}>Comparison groups</Text>
      {d.groups.map((g, i) => (
        <Group key={i} grow align="flex-end" gap="xs">
          <TextInput size="xs" label={`Group ${i + 1}`} value={g.label} onChange={(e) => setGroup(i, { label: e.currentTarget.value })}
            placeholder={i === 0 ? 'e.g. bare glass' : 'e.g. SBA-15'} data-testid={`study-group-label-${i}`} />
          <TagsInput size="xs" label="Capillaries (optional)" value={g.capillary_ids} onChange={(v) => setGroup(i, { capillary_ids: v })} placeholder="registry IDs" />
          <TextInput size="xs" label="Coating batch (optional)" value={g.coating_batch} onChange={(e) => setGroup(i, { coating_batch: e.currentTarget.value })} />
          <ActionIcon variant="subtle" color="red" aria-label={`Remove group ${i + 1}`} style={{ flexGrow: 0 }} disabled={d.groups.length < 2}
            onClick={() => set({ groups: d.groups.filter((_, n) => n !== i) })}><IconTrash size={14} /></ActionIcon>
        </Group>
      ))}
      <Button size="compact-xs" variant="subtle" w="fit-content" onClick={() => set({ groups: [...d.groups, { label: '', capillary_ids: [], coating_batch: '' }] })}>Add group</Button>
      <Group grow align="flex-start">
        <NumberInput size="xs" label="First counted reuse cycle" min={1} value={d.cycMin} onChange={(v) => set({ cycMin: v === '' ? '' : Number(v) })}
          description="1 is a capillary's first run" />
        <NumberInput size="xs" label="Last counted reuse cycle" min={1} value={d.cycMax} onChange={(v) => set({ cycMax: v === '' ? '' : Number(v) })}
          description="empty: no upper limit" />
        <NumberInput size="xs" label="Planned hold (min)" required min={0.1} value={d.hold} onChange={(v) => set({ hold: v === '' ? '' : Number(v) })}
          description="a run without onset is censored at its end" data-testid="study-hold" />
      </Group>
      <Group grow align="flex-start">
        <Select size="xs" label="Time zero" allowDeselect={false} value={d.rule} onChange={(v) => v && set({ rule: v as TimeZeroRule })}
          data={Object.entries(list.time_zero_rules).map(([value, label]) => ({ value, label }))} />
        {d.rule === 'step_start' && <TextInput size="xs" label="Protocol step ID" value={d.step} onChange={(e) => set({ step: e.currentTarget.value })} placeholder="e.g. b3_stabilize" />}
      </Group>
      <Text size="xs" fw={600}>Outcomes and the evidence each requires</Text>
      {d.outcomes.map((o, i) => (
        <Group key={i} grow align="flex-end" gap="xs">
          <TextInput size="xs" label="Outcome" value={o.name} onChange={(e) => setOutcome(i, { name: e.currentTarget.value })} />
          <MultiSelect size="xs" label="Required evidence" data={evidenceOptions} value={o.evidence} onChange={(v) => setOutcome(i, { evidence: v })} />
          <ActionIcon variant="subtle" color="red" aria-label={`Remove outcome ${i + 1}`} style={{ flexGrow: 0 }} disabled={d.outcomes.length < 2}
            onClick={() => set({ outcomes: d.outcomes.filter((_, n) => n !== i) })}><IconTrash size={14} /></ActionIcon>
        </Group>
      ))}
      <Button size="compact-xs" variant="subtle" w="fit-content" onClick={() => set({ outcomes: [...d.outcomes, { name: '', evidence: [] }] })}>Add outcome</Button>
      {error && <Alert color="red" variant="light" p="xs" data-testid="study-error"><Text size="xs">{error}</Text></Alert>}
      <Group gap="xs">
        <Button size="compact-sm" onClick={save} loading={saving} disabled={!d.id.trim()} data-testid="study-save">Save study</Button>
        <Button size="compact-sm" variant="default" onClick={onCancel}>Cancel</Button>
      </Group>
    </Stack>
  );
}
