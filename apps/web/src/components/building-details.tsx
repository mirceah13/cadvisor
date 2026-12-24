'use client'

import { useEffect, useState } from 'react'
import { Users } from 'lucide-react'
import { apiClient } from '@/lib/api-client'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { useToast } from '@/hooks/use-toast'
import { useMessages } from '@/lib/i18n'
import { common } from '@/lib/i18n/common'
import { messages } from './building-details.messages'

/** What the submitter states about the building; nothing here can be read from a plan. */
export interface DeclaredDetails {
  building_use?: string
  occupants_floor?: number
  occupants_building?: number
  exits_floor?: number
  escape_stairs?: number
  escape_doors?: string
  building_height_m?: number
  sprinklers?: boolean
}

type Form = Record<'building_use' | 'occupants_floor' | 'occupants_building' | 'exits_floor' | 'escape_stairs' | 'escape_doors' | 'building_height_m' | 'sprinklers', string>

const EMPTY: Form = {
  building_use: '', occupants_floor: '', occupants_building: '', exits_floor: '',
  escape_stairs: '', escape_doors: '', building_height_m: '', sprinklers: '',
}

export function toForm(d?: DeclaredDetails | null): Form {
  if (!d) return EMPTY
  const text = (v: unknown) => (v === undefined || v === null ? '' : String(v))
  return {
    building_use: text(d.building_use),
    occupants_floor: text(d.occupants_floor),
    occupants_building: text(d.occupants_building),
    exits_floor: text(d.exits_floor),
    escape_stairs: text(d.escape_stairs),
    escape_doors: text(d.escape_doors),
    building_height_m: text(d.building_height_m),
    sprinklers: d.sprinklers === true ? 'yes' : d.sprinklers === false ? 'no' : '',
  }
}

export function toPayload(f: Form) {
  const int = (v: string) => (v.trim() === '' ? null : Math.round(Number(v)))
  return {
    building_use: f.building_use.trim() || null,
    occupants_floor: int(f.occupants_floor),
    occupants_building: int(f.occupants_building),
    exits_floor: int(f.exits_floor),
    escape_stairs: int(f.escape_stairs),
    escape_doors: f.escape_doors.trim() || null,
    building_height_m: f.building_height_m.trim() === '' ? null : Number(f.building_height_m),
    sprinklers: f.sprinklers === 'yes' ? true : f.sprinklers === 'no' ? false : null,
  }
}

// Labels are in the message bundle, under the same keys
const NUMBER_FIELDS: { key: keyof Form; step?: string }[] = [
  { key: 'occupants_floor' },
  { key: 'occupants_building' },
  { key: 'exits_floor' },
  { key: 'escape_stairs' },
  { key: 'building_height_m', step: '0.1' },
]

export function BuildingDetails({
  submissionId,
  declared,
  onSaved,
}: {
  submissionId: string
  declared?: DeclaredDetails | null
  onSaved?: (submission: any) => void
}) {
  const { toast } = useToast()
  const m = useMessages(messages)
  const c = useMessages(common)
  const [form, setForm] = useState<Form>(toForm(declared))
  const [saving, setSaving] = useState(false)

  useEffect(() => setForm(toForm(declared)), [declared])

  const answered = Object.values(form).filter((v) => v.trim() !== '').length
  const set = (key: keyof Form) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) =>
    setForm((f) => ({ ...f, [key]: e.target.value }))

  const save = async (e: React.FormEvent) => {
    e.preventDefault()
    setSaving(true)
    try {
      const updated = await apiClient.put<any>(`/submissions/${submissionId}`, { declared: toPayload(form) })
      onSaved?.(updated)
      toast({ title: m.savedTitle, description: m.savedBody })
    } catch (err: any) {
      const detail = err.response?.data?.detail
      toast({
        variant: 'destructive',
        title: m.saveFailedTitle,
        description: typeof detail === 'string' ? detail : m.saveFailedBody,
      })
    } finally {
      setSaving(false)
    }
  }

  return (
    <Card className="border-2">
      <CardHeader className="border-b">
        <CardTitle className="flex items-center gap-2 text-base">
          <Users className="h-4 w-4" />
          {m.title}
          <span className="rounded-[3px] bg-muted px-1.5 py-0.5 text-xs font-semibold tabular-nums">
            {m.answered(answered, 8)}
          </span>
        </CardTitle>
        <CardDescription>
          {m.description}
        </CardDescription>
      </CardHeader>
      <CardContent className="pt-6">
        <form onSubmit={save} className="space-y-4">
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            <div className="space-y-2 sm:col-span-2 lg:col-span-1">
              <Label htmlFor="bd-use">{m.fields.building_use}</Label>
              <Input id="bd-use" value={form.building_use} onChange={set('building_use')} maxLength={120}
                placeholder={m.usePlaceholder} />
            </div>
            {NUMBER_FIELDS.map((field) => (
              <div key={field.key} className="space-y-2">
                <Label htmlFor={`bd-${field.key}`}>{m.fields[field.key]}</Label>
                <Input id={`bd-${field.key}`} type="number" min={0} step={field.step ?? '1'} inputMode="decimal"
                  value={form[field.key]} onChange={set(field.key)} />
              </div>
            ))}
            <div className="space-y-2 sm:col-span-2">
              <Label htmlFor="bd-doors">{m.fields.escape_doors}</Label>
              <Input id="bd-doors" value={form.escape_doors} onChange={set('escape_doors')} maxLength={300}
                placeholder={m.doorsPlaceholder} />
            </div>
            <div className="space-y-2">
              <Label htmlFor="bd-sprinklers">{m.fields.sprinklers}</Label>
              <select id="bd-sprinklers" value={form.sprinklers} onChange={set('sprinklers')}
                className="flex h-10 w-full rounded-md border border-input bg-background px-3 py-2 text-sm ring-offset-background focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2">
                <option value="">{m.notStated}</option>
                <option value="yes">{c.states.yes}</option>
                <option value="no">{c.states.no}</option>
              </select>
            </div>
          </div>
          <Button type="submit" disabled={saving}>
            {saving ? m.saving : m.saveDetails}
          </Button>
        </form>
      </CardContent>
    </Card>
  )
}
