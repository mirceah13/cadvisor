'use client'

import { useEffect, useState } from 'react'
import { ArrowRight, CheckCircle2, Circle } from 'lucide-react'
import { apiClient } from '@/lib/api-client'
import { Button } from '@/components/ui/button'
import { LoadingLink } from '@/components/loading-link'
import { useMessages } from '@/lib/i18n'
import { messages } from './onboarding-checklist.messages'

interface Onboarding {
  steps: { key: string; done: boolean }[]
  complete: boolean
  next: string | null
  submission_id: string | null
  run_id: string | null
  run_submission_id: string | null
}

const HIDDEN_KEY = 'cadvisor_onboarding_hidden'

/** Where each step is done, given what the organization already has. */
function hrefOf(key: string, state: Onboarding): string {
  switch (key) {
    case 'regulation':
      return '/knowledge-base/upload'
    case 'project':
      return '/projects/new'
    case 'drawing':
      return state.submission_id ? `/submissions/${state.submission_id}` : '/submissions/new'
    case 'analysis':
      return state.submission_id ? `/submissions/${state.submission_id}` : '/submissions'
    default:
      return state.run_id && state.run_submission_id
        ? `/submissions/${state.run_submission_id}/analysis/${state.run_id}`
        : '/submissions'
  }
}

/**
 * The first review as a checklist, ticked from what the organization really
 * has. It goes away when every step is done, or when hidden.
 */
export function OnboardingChecklist() {
  const m = useMessages(messages)
  const [state, setState] = useState<Onboarding | null>(null)
  const [hidden, setHidden] = useState(true)

  useEffect(() => {
    setHidden(window.localStorage.getItem(HIDDEN_KEY) === '1')
    apiClient
      .get<Onboarding>('/dashboard/onboarding')
      .then(setState)
      .catch(() => setState(null))
  }, [])

  if (!state || state.complete || hidden) return null
  const done = state.steps.filter((s) => s.done).length

  const hide = () => {
    window.localStorage.setItem(HIDDEN_KEY, '1')
    setHidden(true)
  }

  return (
    <section aria-label={m.title} className="rounded-lg border bg-card p-5">
      <div className="mb-4 flex items-center justify-between gap-4">
        <div>
          <h2 className="text-base font-semibold">{m.title}</h2>
          <p className="text-sm text-muted-foreground">{m.progress(done, state.steps.length)}</p>
        </div>
        <Button size="sm" variant="ghost" onClick={hide}>
          {m.hide}
        </Button>
      </div>
      <ol className="space-y-3">
        {state.steps.map((step) => {
          const text = m.steps[step.key]
          const isNext = step.key === state.next
          return (
            <li key={step.key} className="flex items-start gap-3">
              {step.done ? (
                <CheckCircle2 className="mt-0.5 h-5 w-5 shrink-0 text-success" aria-hidden />
              ) : (
                <Circle className="mt-0.5 h-5 w-5 shrink-0 text-muted-foreground" aria-hidden />
              )}
              <div className="min-w-0 flex-1">
                <p className={step.done ? 'text-sm text-muted-foreground line-through' : 'text-sm font-medium'}>
                  {text?.title ?? step.key}
                </p>
                {isNext && <p className="mt-0.5 text-sm text-muted-foreground">{text?.text}</p>}
              </div>
              {isNext && (
                <Button size="sm" asChild>
                  <LoadingLink href={hrefOf(step.key, state)}>
                    {m.go}
                    <ArrowRight className="ml-1 h-4 w-4" />
                  </LoadingLink>
                </Button>
              )}
            </li>
          )
        })}
      </ol>
    </section>
  )
}
