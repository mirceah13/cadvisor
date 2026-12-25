'use client'

import { useEffect, useState } from 'react'
import { Check, MessageSquare, HelpCircle, RotateCcw, UserCheck, X } from 'lucide-react'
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
export function FindingReview({ finding, rights, onChanged }: { finding: Reviewable; rights: ReviewRights; onChanged: () => void }) {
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
          {rights.canReview && !decided && (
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
          {rights.canReview && decided && (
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
  findings,
  rights,
  reviewers,
  meId,
}: {
  submissionId: string
  findings: Reviewable[]
  rights: ReviewRights
  reviewers: Member[]
  meId?: string
}) {
  const m = useMessages(messages)
  const { toast } = useToast()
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
    </div>
  )
}
