'use client'

import { useEffect, useState } from 'react'
import Link from 'next/link'
import { LoadingLink } from '@/components/loading-link'
import { DashboardNav } from '@/components/dashboard-nav'
import { Button } from '@/components/ui/button'
import { Card } from '@/components/ui/card'
import { Badge } from '@/components/ui/badge'
import { Plus, BookOpen, FileText, Search, BarChart3 } from 'lucide-react'
import { PageHeader } from '@/components/page-header'
import { useAuth } from '@/hooks/use-auth'
import { apiClient } from '@/lib/api-client'
import { Input } from '@/components/ui/input'
import { useFormat, useMessages } from '@/lib/i18n'
import { label } from '@/lib/i18n/common'
import { messages } from './messages'
import { EmptyScene } from '@/components/landing/brick-scene'

interface KnowledgeSource {
  id: number
  title: string
  type: string
  source_type?: string
  status: string
  created_at: string
  document_count?: number
  chunks_count?: number
  category?: string
  shared?: boolean
}

export default function KnowledgeBasePage() {
  const { accessToken } = useAuth()
  const m = useMessages(messages)
  const fmt = useFormat()
  const [sources, setSources] = useState<KnowledgeSource[]>([])
  const [loading, setLoading] = useState(true)
  const [searchQuery, setSearchQuery] = useState('')

  useEffect(() => {
    const fetchSources = async () => {
      if (!accessToken) return

      try {
        const response = await apiClient.get<any>('/kb/sources', {
          headers: { Authorization: `Bearer ${accessToken}` },
        })
        // Handle both response.data and direct array response
        const sourcesData = Array.isArray(response) ? response : (response.data || [])
        setSources(sourcesData)
      } catch (error) {
        console.error('Failed to fetch knowledge sources:', error)
        setSources([]) // Set empty array on error
      } finally {
        setLoading(false)
      }
    }

    fetchSources()
  }, [accessToken])

  const filteredSources = (sources || []).filter((source) =>
    source.title.toLowerCase().includes(searchQuery.toLowerCase())
  )

  return (
    <>
      <DashboardNav />
      <div className="assemble flex-1 space-y-6 px-4 pb-14 pt-7 sm:px-8 container max-w-7xl">
        <PageHeader
          title={m.title}
          description={m.description}
          actions={
            <>
              <Button variant="outline" size="sm" asChild>
                <LoadingLink href="/knowledge-base/dashboard">
                  <BarChart3 className="mr-2 h-4 w-4" />
                  {m.viewStats}
                </LoadingLink>
              </Button>
              <Button size="sm" asChild>
                <LoadingLink href="/knowledge-base/upload">
                  <Plus className="mr-2 h-4 w-4" />
                  {m.uploadDocument}
                </LoadingLink>
              </Button>
            </>
          }
        />
        <div className="relative">
          <Search className="absolute left-3 top-3 h-4 w-4 text-muted-foreground" />
          <Input
            placeholder={m.searchPlaceholder}
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            className="pl-9 max-w-sm"
          />
        </div>

        {loading ? (
          <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
            {[...Array(6)].map((_, i) => (
              <Card key={i} className="p-6">
                <div className="animate-pulse space-y-3">
                  <div className="h-5 bg-muted rounded w-3/4"></div>
                  <div className="h-4 bg-muted rounded w-full"></div>
                </div>
              </Card>
            ))}
          </div>
        ) : filteredSources.length === 0 && searchQuery === '' ? (
          <div className="well p-12">
            <EmptyScene />
            <BookOpen className="h-8 w-8 text-muted-foreground mx-auto mb-3" />
            <h3 className="text-sm font-medium mb-1">{m.emptyTitle}</h3>
            <p className="text-sm text-muted-foreground mb-4 max-w-md mx-auto">
              {m.emptyHint}
            </p>
            <Button size="sm" asChild>
              <LoadingLink href="/knowledge-base/upload">
                <Plus className="mr-2 h-4 w-4" />
                {m.uploadFirst}
              </LoadingLink>
            </Button>
          </div>
        ) : filteredSources.length === 0 ? (
          <div className="well p-12">
            <EmptyScene />
            <Search className="h-8 w-8 text-muted-foreground mx-auto mb-3" />
            <h3 className="text-sm font-medium mb-1">{m.noResultsTitle}</h3>
            <p className="text-sm text-muted-foreground">
              {m.noMatch(searchQuery)}
            </p>
          </div>
        ) : (
          <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
            {filteredSources.map((source) => (
              <LoadingLink key={source.id} href={`/knowledge-base/${source.id}`}>
                <Card className="p-5 hover:border-foreground/20 transition-colors cursor-pointer">
                  <div className="space-y-3">
                    <div className="flex items-start justify-between gap-3">
                      <h3 className="font-medium line-clamp-2 flex-1 min-w-0">{source.title}</h3>
                      <div className="flex flex-shrink-0 flex-col items-end gap-1">
                        <Badge variant="outline" className="font-normal text-xs">{label(m.sourceType, source.source_type || source.type)}</Badge>
                        {source.shared && (
                          <Badge variant="secondary" className="font-normal text-xs" title={m.includedHint}>{m.included}</Badge>
                        )}
                      </div>
                    </div>
                    <div className="flex items-center justify-between text-xs text-muted-foreground">
                      <span>{m.chunks(source.chunks_count || source.document_count || 0)}</span>
                      <span>{fmt.ago(source.created_at)}</span>
                    </div>
                  </div>
                </Card>
              </LoadingLink>
            ))}
          </div>
        )}
      </div>
    </>
  )
}

