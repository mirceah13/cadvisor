'use client'

import { useEffect, useState } from 'react'
import { Users } from 'lucide-react'
import { apiClient } from '@/lib/api-client'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { useToast } from '@/hooks/use-toast'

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

const NUMBER_FIELDS: { key: keyof Form; label: string; hint?: string; step?: string }[] = [
  { key: 'occupants_floor', label: 'People on this floor' },
  { key: 'occupants_building', label: 'People in the building' },
  { key: 'exits_floor', label: 'Exits from this floor' },
  { key: 'escape_stairs', label: 'Escape stairs' },
  { key: 'building_height_m', label: 'Building height (m)', step: '0.1' },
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
      toast({ title: 'Saved', description: 'The next analysis will use these details.' })
    } catch (err: any) {
      const detail = err.response?.data?.detail
      toast({
        variant: 'destructive',
        title: 'Save failed',
        description: typeof detail === 'string' ? detail : 'Check the values and try again.',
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
          Building details
          <span className="rounded-[3px] bg-muted px-1.5 py-0.5 text-xs font-semibold tabular-nums">
            {answered} of 8 answered
          </span>
        </CardTitle>
        <CardDescription>
          Regulations size exits, doors and stairs by how many people use them, which a plan does not show. Answer
          what you know; a blank stays unknown and is never assumed. Findings that rely on an answer say so.
        </CardDescription>
      </CardHeader>
      <CardContent className="pt-6">
        <form onSubmit={save} className="space-y-4">
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            <div className="space-y-2 sm:col-span-2 lg:col-span-1">
              <Label htmlFor="bd-use">Building use</Label>
              <Input id="bd-use" value={form.building_use} onChange={set('building_use')} maxLength={120}
                placeholder="e.g. offices, warehouse, school" />
            </div>
            {NUMBER_FIELDS.map((field) => (
              <div key={field.key} className="space-y-2">
                <Label htmlFor={`bd-${field.key}`}>{field.label}</Label>
                <Input id={`bd-${field.key}`} type="number" min={0} step={field.step ?? '1'} inputMode="decimal"
                  value={form[field.key]} onChange={set(field.key)} />
              </div>
            ))}
            <div className="space-y-2 sm:col-span-2">
              <Label htmlFor="bd-doors">Doors on the escape route</Label>
              <Input id="bd-doors" value={form.escape_doors} onChange={set('escape_doors')} maxLength={300}
                placeholder="Door tags from the plan, e.g. Ui4, Ui5" />
            </div>
            <div className="space-y-2">
              <Label htmlFor="bd-sprinklers">Sprinklers</Label>
              <select id="bd-sprinklers" value={form.sprinklers} onChange={set('sprinklers')}
                className="flex h-10 w-full rounded-md border border-input bg-background px-3 py-2 text-sm ring-offset-background focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2">
                <option value="">Not stated</option>
                <option value="yes">Yes</option>
                <option value="no">No</option>
              </select>
            </div>
          </div>
          <Button type="submit" disabled={saving}>
            {saving ? 'Saving...' : 'Save details'}
          </Button>
        </form>
      </CardContent>
    </Card>
  )
}
