'use client'

import { useEffect, useState, useCallback } from 'react'
import { DashboardNav } from '@/components/dashboard-nav'
import { PageHeader } from '@/components/page-header'
import { Button } from '@/components/ui/button'
import { Card } from '@/components/ui/card'
import { Badge } from '@/components/ui/badge'
import { Skeleton } from '@/components/ui/skeleton'
import { Input } from '@/components/ui/input'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select'
import { LoadingLink } from '@/components/loading-link'
import { Plus, FolderOpen, Calendar, FileText, Upload, Search, CheckCircle2 } from 'lucide-react'
import { projectsApi, type Project } from '@/lib/api-client'
import { useFormat, useMessages } from '@/lib/i18n'
import { common, label } from '@/lib/i18n/common'
import { messages } from './messages'
import { triggerLoading } from '@/components/global-loading-spinner'
import { useDebounce } from '@/hooks/use-debounce'
import { EmptyScene } from '@/components/landing/brick-scene'

export default function ProjectsPage() {
  const [projects, setProjects] = useState<Project[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [search, setSearch] = useState('')
  const [buildingType, setBuildingType] = useState<string>('')
  const [sort, setSort] = useState('updated_at')
  const debouncedSearch = useDebounce(search, 300)
  const m = useMessages(messages)
  const c = useMessages(common)
  const fmt = useFormat()

  const fetchProjects = useCallback(async () => {
    setLoading(true)
    try {
      const params: Record<string, string> = { sort, order: 'desc' }
      if (debouncedSearch) params.search = debouncedSearch
      if (buildingType) params.building_type = buildingType
      const data = await projectsApi.list(params)
      setProjects(Array.isArray(data) ? data : [])
      setError(null)
    } catch (err: any) {
      setError(err?.response?.data?.detail || err?.message || m.loadFailed)
      setProjects([])
    } finally {
      setLoading(false)
    }
  }, [debouncedSearch, buildingType, sort, m])

  useEffect(() => {
    fetchProjects()
  }, [fetchProjects])

  return (
    <>
      <DashboardNav />
      <div className="assemble flex-1 space-y-6 px-4 pb-14 pt-7 sm:px-8 container max-w-7xl">
        <PageHeader
          title={m.title}
          description={m.description}
          actions={
            <Button size="sm" asChild onClick={() => triggerLoading()}>
              <LoadingLink href="/projects/new">
                <Plus className="mr-2 h-4 w-4" />
                {m.newProject}
              </LoadingLink>
            </Button>
          }
        />

        {/* Search / Filter toolbar */}
        <div className="flex flex-wrap gap-3">
          <div className="relative flex-1 min-w-[200px]">
            <Search className="absolute left-2.5 top-2.5 h-4 w-4 text-muted-foreground pointer-events-none" />
            <Input
              placeholder={m.searchPlaceholder}
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              className="pl-9"
            />
          </div>
          <Select value={buildingType || 'all'} onValueChange={(v) => setBuildingType(v === 'all' ? '' : v)}>
            <SelectTrigger className="w-[160px]">
              <SelectValue placeholder={m.allTypes} />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="all">{m.allTypes}</SelectItem>
              <SelectItem value="building">{m.types.building}</SelectItem>
              <SelectItem value="infrastructure">{m.types.infrastructure}</SelectItem>
              <SelectItem value="mechanical">{m.types.mechanical}</SelectItem>
              <SelectItem value="electrical">{m.types.electrical}</SelectItem>
              <SelectItem value="other">{m.types.other}</SelectItem>
            </SelectContent>
          </Select>
          <Select value={sort} onValueChange={setSort}>
            <SelectTrigger className="w-[160px]">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="updated_at">{m.sortUpdated}</SelectItem>
              <SelectItem value="created_at">{m.sortCreated}</SelectItem>
              <SelectItem value="name">{m.sortName}</SelectItem>
              <SelectItem value="submissions">{m.sortSubmissions}</SelectItem>
            </SelectContent>
          </Select>
        </div>

        {loading ? (
          <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
            {[...Array(6)].map((_, i) => (
              <Card key={i} className="p-6">
                <div className="space-y-3">
                  <div className="flex items-start justify-between">
                    <Skeleton className="h-6 w-32" />
                    <Skeleton className="h-5 w-16 rounded-[3px]" />
                  </div>
                  <Skeleton className="h-4 w-full" />
                  <Skeleton className="h-4 w-2/3" />
                  <div className="flex gap-4">
                    <Skeleton className="h-3 w-24" />
                    <Skeleton className="h-3 w-28" />
                  </div>
                </div>
              </Card>
            ))}
          </div>
        ) : error ? (
          <div className="rounded-md border border-destructive/30 bg-destructive/5 p-6 text-center">
            <p className="text-sm text-muted-foreground mb-3">{error}</p>
            <Button variant="outline" size="sm" onClick={fetchProjects}>{c.actions.retry}</Button>
          </div>
        ) : projects.length === 0 ? (
          <div className="well p-12">
            <EmptyScene />
            <FolderOpen className="h-8 w-8 text-muted-foreground mx-auto mb-3" />
            <h3 className="text-sm font-medium mb-1">
              {debouncedSearch || buildingType ? m.noMatch : m.empty}
            </h3>
            <p className="text-sm text-muted-foreground mb-4">
              {debouncedSearch || buildingType
                ? m.noMatchHint
                : m.emptyHint}
            </p>
            {!debouncedSearch && !buildingType && (
              <Button size="sm" asChild onClick={() => triggerLoading()}>
                <LoadingLink href="/projects/new"><Plus className="mr-2 h-4 w-4" />{m.createProject}</LoadingLink>
              </Button>
            )}
          </div>
        ) : (
          <div className="grid gap-3 md:grid-cols-2 lg:grid-cols-3">
            {projects.map((project) => {
              const total = project._count?.submissions ?? 0
              const analyzed = project._count?.analyzed ?? 0
              const reference = project.last_analysis_at ?? project.updated_at
              return (
                <Card key={project.id} className="p-5 h-full hover:border-foreground/20 transition-colors group relative">
                  <LoadingLink href={`/projects/${project.id}`} className="absolute inset-0 z-0" />
                  <div className="relative z-10 space-y-3 pointer-events-none">
                    <div className="flex items-start justify-between gap-2">
                      <h3 className="font-medium line-clamp-1 group-hover:text-primary transition-colors">
                        {project.name}
                      </h3>
                      {project.building_type && (
                        <Badge variant="secondary" className="shrink-0 text-xs">{label(m.types, project.building_type)}</Badge>
                      )}
                    </div>
                    {project.description && (
                      <p className="text-xs text-muted-foreground line-clamp-2">{project.description}</p>
                    )}
                    <div className="flex items-center gap-4 text-xs text-muted-foreground pt-2 border-t">
                      <span className="flex items-center gap-1">
                        <FileText className="h-3 w-3" />
                        {m.submissions(total)}
                      </span>
                      {total > 0 && (
                        <span className="flex items-center gap-1">
                          <CheckCircle2 className="h-3 w-3 text-success" />
                          {m.analyzedOf(analyzed, total)}
                        </span>
                      )}
                      <span className="flex items-center gap-1 ml-auto">
                        <Calendar className="h-3 w-3" />
                        {fmt.ago(reference)}
                      </span>
                    </div>
                  </div>
                  {/* New Submission shortcut */}
                  <div className="relative z-10 mt-3 pointer-events-auto">
                    <Button
                      size="sm"
                      variant="ghost"
                      className="w-full justify-start text-xs text-muted-foreground h-7 opacity-0 group-hover:opacity-100 transition-opacity"
                      asChild
                      onClick={(e) => { e.stopPropagation(); triggerLoading() }}
                    >
                      <LoadingLink href={`/submissions/new?project=${project.id}`}>
                        <Upload className="mr-1.5 h-3 w-3" />
                        {m.newSubmission}
                      </LoadingLink>
                    </Button>
                  </div>
                </Card>
              )
            })}
          </div>
        )}
      </div>
    </>
  )
}
