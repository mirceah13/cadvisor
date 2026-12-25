'use client'

import { useEffect, useState } from 'react'
import { Check, CheckCircle2, FileWarning, Lock, MessageSquare, HelpCircle, RotateCcw, UserCheck, X } from 'lucide-react'
import { apiClient } from '@/lib/api-client'
import { Button } from '@/components/ui/button'
import { Textarea } from '@/components/ui/textarea'
import { Progress } from '@/components/ui/progress'
import { useToast } from '@/hooks/use-toast'
import { useFormat, useMessages } from '@/lib/i18n'
import { messages } from './finding-review.messages'

export interface Review {
  id: string
  action: string
  by?: string | null
  by_id?: string
  notes?: string | null
  final_statement?: string | null
  at: string
}

/** How far the review of a run is, and its outcome once complete. */
export interface ReviewState {
  total: number
  decided: number
  pending: number
  needs_info: number
  accepted: number
  rejected: number
  complete: boolean
  outcome: 'approved' | 'changes_requested' | null
  by?: string | null
  at?: string | null
  note?: string | null
  can_approve: boolean
  can_request_changes: boolean
}

export interface Reviewable {
  id: string
  status: string
  reviews?: Review[]
}

/** What the signed-in person may do with findings, from their role in the organization. */
export interface ReviewRights {
  canReview: boolean
  canComment: boolean
}

interface Member {
  user_id: string
  name?: string | null
  email: string
  role: string
  status: string
  is_you: boolean
}

const REVIEW_ROLES = ['owner', 'admin', 'reviewer']
const COMMENT_ROLES = [...REVIEW_ROLES, 'contributor']

/** The signed-in person's rights, and the members who can be asked to review. */
export function useReviewTeam() {
  const [members, setMembers] = useState<Member[]>([])
  useEffect(() => {
    apiClient
      .get<Member[]>('/organizations/members')
      .then((list) => setMembers(Array.isArray(list) ? list : []))
      .catch(() => setMembers([]))
  }, [])
  const me = members.find((m) => m.is_you)
  const rights: ReviewRights = {
    canReview: !!me && REVIEW_ROLES.includes(me.role),
    canComment: !!me && COMMENT_ROLES.includes(me.role),
  }
  const reviewers = members.filter((m) => m.status === 'active' && REVIEW_ROLES.includes(m.role))
  return { rights, reviewers, me }
}

type Open = null | 'accept' | 'reject' | 'needs_info' | 'comment'

/** Under a finding: what was decided and said about it, and the controls to decide or comment. */
export function FindingReview({
  finding,
  rights,
  onChanged,
  locked = false,
}: {
  finding: Reviewable
  rights: ReviewRights
  onChanged: () => void
  /** The review is complete: people can still comment, nobody can decide. */
  locked?: boolean
}) {
  const m = useMessages(messages)
  const fmt = useFormat()
  const { toast } = useToast()
  const [open, setOpen] = useState<Open>(null)
  const [text, setText] = useState('')
  const [busy, setBusy] = useState(false)
  const reviews = finding.reviews ?? []
  const decided = finding.status === 'accepted' || finding.status === 'rejected'

  const close = () => {
    setOpen(null)
    setText('')
  }

  const submit = async (action: Exclude<Open, null>) => {
    const note = text.trim()
    if ((action === 'needs_info' || action === 'comment') && !note) return
    setBusy(true)
    try {
      if (action === 'comment') {
        await apiClient.post(`/feedback/findings/${finding.id}/comments`, { text: note })
      } else {
        await apiClient.post('/feedback/feedback', { finding_id: finding.id, action, notes: note || undefined })
      }
      close()
      onChanged()
    } catch (err: any) {
      toast({ title: m.failed, description: err?.response?.data?.detail, variant: 'destructive' })
    } finally {
      setBusy(false)
    }
  }

  const reopen = async () => {
    setBusy(true)
    try {
      await apiClient.put(`/feedback/findings/${finding.id}/status`, { status: 'pending' })
      onChanged()
    } catch (err: any) {
      toast({ title: m.failed, description: err?.response?.data?.detail, variant: 'destructive' })
    } finally {
      setBusy(false)
    }
  }

  if (!reviews.length && !rights.canComment) return null

  return (
    <div className="mt-3 border-t pt-3">
      {reviews.length > 0 && (
        <ul className="mb-3 space-y-2">
          {reviews.map((r) => (
            <li key={r.id} className="text-sm">
              <span className="font-medium">{r.by || m.someone}</span>{' '}
              <span className="text-muted-foreground">
                {m.did[r.action] ?? r.action} · {fmt.dateTime(r.at)}
              </span>
              {r.notes && <p className="mt-0.5 whitespace-pre-wrap">{r.notes}</p>}
              {r.final_statement && <p className="mt-0.5 whitespace-pre-wrap italic">{r.final_statement}</p>}
            </li>
          ))}
        </ul>
      )}

      {open ? (
        <div className="space-y-2">
          <Textarea
            autoFocus
            rows={2}
            value={text}
            onChange={(e) => setText(e.target.value)}
            placeholder={open === 'comment' ? m.commentPlaceholder : open === 'needs_info' ? m.noteRequired : m.notePlaceholder}
            aria-label={open === 'comment' ? m.addComment : open === 'needs_info' ? m.noteRequired : m.notePlaceholder}
          />
          <div className="flex gap-2">
            <Button
              size="sm"
              disabled={busy || ((open === 'needs_info' || open === 'comment') && !text.trim())}
              variant={open === 'reject' ? 'destructive' : 'default'}
              onClick={() => submit(open)}
            >
              {open === 'accept' ? m.accept : open === 'reject' ? m.reject : open === 'needs_info' ? m.needsInfo : m.send}
            </Button>
            <Button size="sm" variant="ghost" onClick={close} disabled={busy}>
              {m.cancel}
            </Button>
          </div>
        </div>
      ) : (
        <div className="flex flex-wrap gap-2">
          {rights.canReview && !locked && !decided && (
            <>
              <Button size="sm" variant="outline" onClick={() => setOpen('accept')}>
                <Check className="mr-1 h-4 w-4" />
                {m.accept}
              </Button>
              <Button size="sm" variant="outline" onClick={() => setOpen('reject')}>
                <X className="mr-1 h-4 w-4" />
                {m.reject}
              </Button>
              <Button size="sm" variant="outline" onClick={() => setOpen('needs_info')}>
                <HelpCircle className="mr-1 h-4 w-4" />
                {m.needsInfo}
              </Button>
            </>
          )}
          {rights.canReview && !locked && decided && (
            <Button size="sm" variant="outline" onClick={reopen} disabled={busy}>
              <RotateCcw className="mr-1 h-4 w-4" />
              {m.reopen}
            </Button>
          )}
          {rights.canComment && (
            <Button size="sm" variant="ghost" onClick={() => setOpen('comment')}>
              <MessageSquare className="mr-1 h-4 w-4" />
              {m.comment}
            </Button>
          )}
        </div>
      )}
    </div>
  )
}

/** How far the review of a run has got, and who is asked to do it. */
export function ReviewBar({
  submissionId,
  runId,
  review,
  findings,
  rights,
  reviewers,
  meId,
  onChanged,
}: {
  submissionId: string
  runId: string
  review?: ReviewState | null
  findings: Reviewable[]
  rights: ReviewRights
  reviewers: Member[]
  meId?: string
  onChanged: () => void
}) {
  const m = useMessages(messages)
  const fmt = useFormat()
  const { toast } = useToast()
  const [completing, setCompleting] = useState(false)
  const [outcome, setOutcome] = useState<'approved' | 'changes_requested'>('changes_requested')
  const [note, setNote] = useState('')
  const [busy, setBusy] = useState(false)

  const finish = async () => {
    setBusy(true)
    try {
      await apiClient.post(`/feedback/runs/${runId}/review`, { outcome, note: note.trim() || undefined })
      setCompleting(false)
      setNote('')
      toast({ title: m.completed })
      onChanged()
    } catch (err: any) {
      toast({ title: m.failed, description: err?.response?.data?.detail, variant: 'destructive' })
    } finally {
      setBusy(false)
    }
  }

  const reopenReview = async () => {
    setBusy(true)
    try {
      await apiClient.delete(`/feedback/runs/${runId}/review`)
      toast({ title: m.reopened })
      onChanged()
    } catch (err: any) {
      toast({ title: m.failed, description: err?.response?.data?.detail, variant: 'destructive' })
    } finally {
      setBusy(false)
    }
  }
  const [reviewer, setReviewer] = useState<{ id: string | null; name: string | null }>({ id: null, name: null })
  const [choosing, setChoosing] = useState(false)

  useEffect(() => {
    apiClient
      .get<{ reviewer_id?: string | null; reviewer_name?: string | null }>(`/submissions/${submissionId}`)
      .then((s) => setReviewer({ id: s.reviewer_id ?? null, name: s.reviewer_name ?? null }))
      .catch(() => {})
  }, [submissionId])

  const assign = async (id: string | null) => {
    try {
      const result = await apiClient.put<{ reviewer_id: string | null; reviewer_name: string | null }>(
        `/submissions/${submissionId}/reviewer`,
        { reviewer_id: id }
      )
      setReviewer({ id: result.reviewer_id, name: result.reviewer_name })
      setChoosing(false)
      toast({ title: id === null ? m.unassigned : id === meId ? m.assignedSelf : m.assigned })
    } catch (err: any) {
      toast({ title: m.failed, description: err?.response?.data?.detail, variant: 'destructive' })
    }
  }

  const total = findings.length
  const done = findings.filter((f) => f.status === 'accepted' || f.status === 'rejected' || f.status === 'modified').length
  const waiting = findings.filter((f) => f.status === 'needs_info').length
  const pending = total - done - waiting
  const complete = !!review?.complete
  // an approval is not offered while a finding waits for information
  const canApprove = pending === 0 && waiting === 0

  return (
    <div className="mb-6 rounded-lg border bg-card p-4">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div className="min-w-[14rem] flex-1">
          <p className="text-sm font-semibold">{m.reviewProgress}</p>
          {total > 0 && (
            <>
              <Progress value={(done / total) * 100} className="my-2 h-2" aria-label={m.reviewed(done, total)} />
              <p className="text-sm text-muted-foreground">
                {done === total ? m.allReviewed : m.reviewed(done, total)}
                {waiting > 0 && ` · ${m.waiting(waiting)}`}
              </p>
            </>
          )}
        </div>
        <div className="flex flex-wrap items-center gap-2 text-sm">
          <UserCheck className="h-4 w-4 text-muted-foreground" aria-hidden />
          <span className="text-muted-foreground">{m.reviewer}:</span>
          <span className="font-medium">{reviewer.name ?? m.nobody}</span>
          {rights.canReview && !choosing && (
            <>
              {reviewer.id !== meId && meId && (
                <Button size="sm" variant="outline" onClick={() => assign(meId)}>
                  {m.assignToMe}
                </Button>
              )}
              {reviewers.length > 1 && (
                <Button size="sm" variant="ghost" onClick={() => setChoosing(true)}>
                  {m.assign}
                </Button>
              )}
              {reviewer.id && (
                <Button size="sm" variant="ghost" onClick={() => assign(null)}>
                  {m.unassign}
                </Button>
              )}
            </>
          )}
          {rights.canReview && !complete && !completing && total > 0 && (
            <Button size="sm" onClick={() => { setOutcome(canApprove ? 'approved' : 'changes_requested'); setCompleting(true) }} disabled={pending > 0}>
              <CheckCircle2 className="mr-1 h-4 w-4" />
              {m.complete}
            </Button>
          )}
          {choosing && (
            <select
              autoFocus
              aria-label={m.chooseReviewer}
              className="h-9 rounded-md border bg-background px-2 text-sm"
              defaultValue=""
              onChange={(e) => e.target.value && assign(e.target.value)}
              onBlur={() => setChoosing(false)}
            >
              <option value="" disabled>
                {m.chooseReviewer}
              </option>
              {reviewers.map((r) => (
                <option key={r.user_id} value={r.user_id}>
                  {r.name || r.email}
                </option>
              ))}
            </select>
          )}
        </div>
      </div>

      {rights.canReview && !complete && pending > 0 && total > 0 && (
        <p className="mt-3 text-xs text-muted-foreground">{m.stillPending(pending)}</p>
      )}

      {completing && !complete && (
        <div className="mt-4 border-t pt-4">
          <p className="text-sm font-semibold">{m.completeTitle}</p>
          <div className="mt-2 grid gap-2 sm:grid-cols-2" role="radiogroup" aria-label={m.completeTitle}>
            {(['approved', 'changes_requested'] as const).map((choice) => {
              const off = choice === 'approved' && !canApprove
              return (
                <button
                  key={choice}
                  type="button"
                  role="radio"
                  aria-checked={outcome === choice}
                  disabled={off}
                  onClick={() => setOutcome(choice)}
                  className={`rounded-md border-2 p-3 text-left transition-colors disabled:cursor-not-allowed disabled:opacity-50 ${
                    outcome === choice ? 'border-primary bg-primary/5' : 'border-border hover:border-primary/50'
                  }`}
                >
                  <span className="flex items-center gap-2 text-sm font-semibold">
                    {choice === 'approved' ? <CheckCircle2 className="h-4 w-4 text-success" /> : <FileWarning className="h-4 w-4 text-warning" />}
                    {choice === 'approved' ? m.approved : m.changesRequested}
                  </span>
                  <span className="mt-1 block text-xs text-muted-foreground">
                    {off ? m.cannotApprove : choice === 'approved' ? m.approvedHint : m.changesRequestedHint}
                  </span>
                </button>
              )
            })}
          </div>
          <Textarea
            rows={2}
            className="mt-3"
            value={note}
            onChange={(e) => setNote(e.target.value)}
            placeholder={m.outcomeNote}
            aria-label={m.outcomeNote}
          />
          <div className="mt-3 flex gap-2">
            <Button size="sm" onClick={finish} disabled={busy}>
              {m.confirm}
            </Button>
            <Button size="sm" variant="ghost" onClick={() => setCompleting(false)} disabled={busy}>
              {m.cancel}
            </Button>
          </div>
        </div>
      )}

      {complete && review && (
        <div
          className={`mt-4 rounded-md border-2 p-3 ${
            review.outcome === 'approved' ? 'border-success/40 bg-success/5' : 'border-warning/50 bg-warning/5'
          }`}
        >
          <div className="flex flex-wrap items-center justify-between gap-3">
            <p className="flex flex-wrap items-center gap-2 text-sm">
              {review.outcome === 'approved' ? <CheckCircle2 className="h-4 w-4 text-success" /> : <FileWarning className="h-4 w-4 text-warning" />}
              <span className="font-semibold">{review.outcome === 'approved' ? m.approved : m.changesRequested}</span>
              <span className="text-muted-foreground">
                {m.outcomeBy(review.by || m.someone, review.at ? fmt.dateTime(review.at) : '')} · {m.counts(review.accepted, review.rejected)}
              </span>
            </p>
            {rights.canReview && (
              <Button size="sm" variant="outline" onClick={reopenReview} disabled={busy}>
                <RotateCcw className="mr-1 h-4 w-4" />
                {m.reopenReview}
              </Button>
            )}
          </div>
          {review.note && <p className="mt-2 whitespace-pre-wrap text-sm">{review.note}</p>}
          <p className="mt-2 flex items-center gap-1.5 text-xs text-muted-foreground">
            <Lock className="h-3.5 w-3.5" />
            {m.closed}
          </p>
        </div>
      )}
    </div>
  )
}
