'use client'

import { useEffect, useState } from 'react'
import { Download, ExternalLink, Loader2 } from 'lucide-react'
import { apiClient } from '@/lib/api-client'
import { Button } from '@/components/ui/button'
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from '@/components/ui/dialog'
import { useMessages } from '@/lib/i18n'
import { messages } from './pdf-viewer.messages'

/** A PDF to show: where the API serves it, what to call it, and the name to save it under. */
export interface PdfDocument {
  src: string
  title: string
  subtitle?: string
  filename: string
}

/**
 * A PDF shown inside the app. The document is fetched once with the person's
 * session, so the copy on screen is the copy the Download button saves.
 */
export function PdfViewer({ document: shown, onClose }: { document: PdfDocument | null; onClose: () => void }) {
  const m = useMessages(messages)
  const [url, setUrl] = useState<string | null>(null)
  const [failed, setFailed] = useState(false)
  const [attempt, setAttempt] = useState(0)
  const src = shown?.src

  useEffect(() => {
    if (!src) return
    let cancelled = false
    let made: string | null = null
    setUrl(null)
    setFailed(false)
    apiClient
      .fetchBlob(src, 'application/pdf')
      .then((blob) => {
        if (cancelled) return
        made = window.URL.createObjectURL(blob)
        setUrl(made)
      })
      .catch(() => !cancelled && setFailed(true))
    return () => {
      cancelled = true
      if (made) window.URL.revokeObjectURL(made)
    }
  }, [src, attempt])

  return (
    <Dialog open={!!shown} onOpenChange={(open) => !open && onClose()}>
      <DialogContent className="flex h-[calc(100dvh-3rem)] max-w-5xl flex-col gap-3 overflow-hidden p-4 sm:p-5">
        <DialogHeader className="pr-8 text-left">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div className="min-w-0">
              <DialogTitle className="truncate">{shown?.title}</DialogTitle>
              <DialogDescription className="truncate">{shown?.subtitle ?? shown?.filename}</DialogDescription>
            </div>
            {url && shown && (
              <div className="flex gap-2">
                <Button size="sm" variant="outline" asChild>
                  <a href={url} download={shown.filename}>
                    <Download className="mr-2 h-4 w-4" />
                    {m.download}
                  </a>
                </Button>
                <Button size="sm" variant="ghost" asChild>
                  <a href={url} target="_blank" rel="noreferrer" title={m.newTab} aria-label={m.newTab}>
                    <ExternalLink className="h-4 w-4" />
                  </a>
                </Button>
              </div>
            )}
          </div>
        </DialogHeader>

        <div className="min-h-0 flex-1 overflow-hidden rounded-md border bg-muted">
          {failed ? (
            <div className="flex h-full flex-col items-center justify-center gap-3 p-6 text-center">
              <p className="text-sm text-muted-foreground">{m.failed}</p>
              <Button size="sm" variant="outline" onClick={() => setAttempt(attempt + 1)}>
                {m.retry}
              </Button>
            </div>
          ) : url && shown ? (
            <iframe src={url} title={shown.title} className="h-full w-full bg-white" />
          ) : (
            <div className="flex h-full items-center justify-center gap-2 text-sm text-muted-foreground" role="status">
              <Loader2 className="h-4 w-4 animate-spin" />
              {m.loading}
            </div>
          )}
        </div>
        <p className="text-xs text-muted-foreground">{m.hint}</p>
      </DialogContent>
    </Dialog>
  )
}
