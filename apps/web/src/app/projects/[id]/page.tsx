'use client'

import { useEffect, useState } from 'react'
import { useParams } from 'next/navigation'
import { useLoadingRouter } from '@/hooks/use-loading-router'
import Link from 'next/link'
import { DashboardNav } from '@/components/dashboard-nav'
import { PageHeader } from '@/components/page-header'
import { Button } from '@/components/ui/button'
import { Card } from '@/components/ui/card'
import { Badge } from '@/components/ui/badge'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Textarea } from '@/components/ui/textarea'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select'
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from '@/components/ui/alert-dialog'
import {
  Dialog,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { projectsApi, type Project, type ProjectSubmission, type ProjectFindingsSummary } from '@/lib/api-client'
import { Upload, Trash2, Pencil, FileText, Calendar, CheckCircle2, BarChart3, ExternalLink } from 'lucide-react'
import { useFormat, useMessages } from '@/lib/i18n'
import { common, label } from '@/lib/i18n/common'
import { messages as projectMessages } from '../messages'
import { messages } from './messages'
import { LoadingSkeleton } from '@/components/loading-skeleton'
import { triggerLoading } from '@/components/global-loading-spinner'
import { EmptyScene } from '@/components/landing/brick-scene'

const SEVERITY_CONFIG = [
  { key: 'critical' as const, color: 'bg-destructive' },
  { key: 'high' as const, color: 'bg-plate' },
  { key: 'medium' as const, color: 'bg-chart-5' },
  { key: 'low' as const, color: 'bg-info' },
]

export default function ProjectDetailPage() {
  const params = useParams()
  const router = useLoadingRouter()
  const projectId = params.id as string

  const [project, setProject] = useState<Project | null>(null)
  const [submissions, setSubmissions] = useState<ProjectSubmission[]>([])
  const [findingsSummary, setFindingsSummary] = useState<ProjectFindingsSummary | null>(null)
  const [loading, setLoading] = useState(true)
  const [deleting, setDeleting] = useState(false)
  const [showDeleteConfirm, setShowDeleteConfirm] = useState(false)
  const [showEditDialog, setShowEditDialog] = useState(false)
  const [editForm, setEditForm] = useState({ name: '', description: '', type: '' })
  const [saving, setSaving] = useState(false)
  const m = useMessages(messages)
  const c = useMessages(common)
  const types = useMessages(projectMessages).types
  const fmt = useFormat()

  useEffect(() => {
    const fetchAll = async () => {
      if (!projectId) return
      try {
        const [projectData, submissionsData] = await Promise.all([
          projectsApi.get(projectId),
          projectsApi.getSubmissions(projectId),
        ])
        setProject(projectData)
        setSubmissions(Array.isArray(submissionsData) ? submissionsData : [])
        setEditForm({
          name: projectData.name,
          description: projectData.description ?? '',
          type: projectData.building_type ?? 'building',
        })
      } catch (err) {
        console.error('Failed to fetch project:', err)
      } finally {
        setLoading(false)
      }
    }
    fetchAll()
  }, [projectId])

  const loadFindingsSummary = async () => {
    if (findingsSummary || !projectId) return
    try {
      const data = await projectsApi.getFindingsSummary(projectId)
      setFindingsSummary(data)
    } catch (err) {
      console.error('Failed to fetch findings summary:', err)
    }
  }

  const handleDelete = async () => {
    setDeleting(true)
    try {
      await projectsApi.remove(projectId)
      router.push('/projects')
    } catch (err: any) {
      alert(err?.response?.data?.detail || m.deleteFailed)
      setDeleting(false)
      setShowDeleteConfirm(false)
    }
  }

  const handleEdit = async (e: React.FormEvent) => {
    e.preventDefault()
    setSaving(true)
    try {
      const updated = await projectsApi.update(projectId, editForm)
      setProject(updated)
      setShowEditDialog(false)
    } catch (err: any) {
      alert(err?.response?.data?.detail || m.updateFailed)
    } finally {
      setSaving(false)
    }
  }

  if (loading) {
    return (
      <>
        <DashboardNav />
        <div className="assemble flex-1 px-4 pb-14 pt-7 sm:px-8 container">
          <LoadingSkeleton />
        </div>
      </>
    )
  }

  if (!project) {
    return (
      <>
        <DashboardNav />
        <div className="assemble flex-1 px-4 pb-14 pt-7 sm:px-8 container">
          <Card className="p-12 text-center">
            <h3 className="text-lg font-semibold mb-2">{m.notFound}</h3>
            <Button asChild>
              <Link href="/projects">{m.backToProjects}</Link>
            </Button>
          </Card>
        </div>
      </>
    )
  }

  const total = project._count?.submissions ?? submissions.length
  const analyzed = project._count?.analyzed ?? 0

  return (
    <>
      <DashboardNav />
      <div className="assemble flex-1 space-y-6 px-4 pb-14 pt-7 sm:px-8 container max-w-7xl">
        <PageHeader
          title={project.name}
          description={project.description ?? undefined}
          actions={
            <>
              <Button variant="outline" size="sm" onClick={() => setShowEditDialog(true)}>
                <Pencil className="mr-2 h-4 w-4" />
                {c.actions.edit}
              </Button>
              <Button variant="outline" size="sm" asChild onClick={() => triggerLoading()}>
                <Link href={`/submissions/new?project=${project.id}`}>
                  <Upload className="mr-2 h-4 w-4" />
                  {m.uploadSubmission}
                </Link>
              </Button>
              <Button
                variant="ghost"
                size="sm"
                className="text-muted-foreground hover:text-destructive"
                onClick={() => setShowDeleteConfirm(true)}
                disabled={deleting}
              >
                <Trash2 className="h-4 w-4" />
              </Button>
            </>
          }
        />

        {/* Project metadata strip */}
        <div className="flex flex-wrap gap-4 text-sm text-muted-foreground">
          {project.building_type && (
            <Badge variant="secondary">{label(types, project.building_type)}</Badge>
          )}
          <span className="flex items-center gap-1">
            <FileText className="h-4 w-4" />
            {m.submissions(total)}
          </span>
          {total > 0 && (
            <span className="flex items-center gap-1">
              <CheckCircle2 className="h-4 w-4 text-success" />
              {m.analyzed(analyzed)}
            </span>
          )}
          <span className="flex items-center gap-1">
            <Calendar className="h-4 w-4" />
            {m.updated(fmt.ago(project.last_analysis_at ?? project.updated_at))}
          </span>
        </div>

        <Tabs defaultValue="submissions" className="space-y-4">
          <TabsList>
            <TabsTrigger value="submissions">{m.tabSubmissions}</TabsTrigger>
            <TabsTrigger value="findings" onClick={loadFindingsSummary}>{m.tabFindings}</TabsTrigger>
            <TabsTrigger value="reports">{m.tabReports}</TabsTrigger>
          </TabsList>

          <TabsContent value="submissions" className="space-y-4">
            {submissions.length === 0 ? (
              <div className="well p-12">
                <EmptyScene />
                <h3 className="text-sm font-medium mb-1">{m.noSubmissions}</h3>
                <p className="text-xs text-muted-foreground mb-4">{m.noSubmissionsHint}</p>
                <Button size="sm" asChild onClick={() => triggerLoading()}>
                  <Link href={`/submissions/new?project=${project.id}`}>
                    <Upload className="mr-2 h-4 w-4" />{m.uploadSubmission}
                  </Link>
                </Button>
              </div>
            ) : (
              <div className="grid gap-3">
                {submissions.map((submission) => (
                  <Link key={submission.id} href={`/submissions/${submission.id}`} className="block group">
                    <Card className="p-4 hover:border-foreground/20 transition-colors">
                      <div className="flex items-center justify-between gap-4">
                        <div className="flex-1 min-w-0">
                          <h4 className="text-sm font-medium group-hover:text-primary transition-colors truncate">
                            {submission.name}
                          </h4>
                          <p className="text-xs text-muted-foreground mt-0.5">
                            {fmt.ago(submission.created_at)}
                          </p>
                        </div>
                        <div className="flex items-center gap-3 shrink-0">
                          {submission.findings_count !== undefined && (
                            <span className="text-sm font-medium tabular-nums">{m.findings(submission.findings_count)}</span>
                          )}
                          <Badge variant={submission.status === 'completed' ? 'default' : 'secondary'} className="text-xs">
                            {label({ ...c.status, ...m.submissionStatus }, submission.status)}
                          </Badge>
                        </div>
                      </div>
                    </Card>
                  </Link>
                ))}
              </div>
            )}
          </TabsContent>

          <TabsContent value="findings">
            {!findingsSummary ? (
              <Card className="p-12 text-center">
                <p className="text-sm text-muted-foreground">{m.loadingFindings}</p>
              </Card>
            ) : findingsSummary.total === 0 ? (
              <div className="well p-12">
                <EmptyScene />
                <BarChart3 className="h-8 w-8 text-muted-foreground mx-auto mb-3" />
                <p className="text-sm text-muted-foreground">{m.noFindings}</p>
              </div>
            ) : (
              <div className="space-y-4">
                <Card className="p-6">
                  <div className="mb-4 flex items-center justify-between">
                    <h3 className="text-sm font-medium">{m.findingsDistribution}</h3>
                    <span className="text-sm text-muted-foreground">{m.total(findingsSummary.total)}</span>
                  </div>
                  <div className="space-y-3">
                    {SEVERITY_CONFIG.map(({ key, color }) => {
                      const count = findingsSummary[key]
                      const pct = findingsSummary.total > 0 ? (count / findingsSummary.total) * 100 : 0
                      return (
                        <div key={key} className="flex items-center gap-3">
                          <span className="w-16 text-xs text-muted-foreground">{m.severity[key]}</span>
                          <div className="flex-1 h-2 bg-muted rounded-[3px] overflow-hidden">
                            <div className={`h-full ${color} rounded-[3px] transition-all`} style={{ width: `${pct}%` }} />
                          </div>
                          <span className="w-8 text-xs text-right tabular-nums">{count}</span>
                        </div>
                      )
                    })}
                  </div>
                </Card>
              </div>
            )}
          </TabsContent>

          <TabsContent value="reports">
            <Card className="p-8 text-center space-y-3">
              <BarChart3 className="h-8 w-8 text-muted-foreground mx-auto" />
              <p className="text-sm font-medium">{m.reportsTitle}</p>
              <p className="text-xs text-muted-foreground">{m.reportsHint}</p>
              <Button size="sm" variant="outline" asChild onClick={() => triggerLoading()}>
                <Link href={`/submissions?project=${project.id}`}>
                  <ExternalLink className="mr-2 h-4 w-4" />
                  {m.viewSubmissions}
                </Link>
              </Button>
            </Card>
          </TabsContent>
        </Tabs>
      </div>

      {/* Edit dialog */}
      <Dialog open={showEditDialog} onOpenChange={setShowEditDialog}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>{m.editProject}</DialogTitle>
          </DialogHeader>
          <form onSubmit={handleEdit} className="space-y-4">
            <div className="space-y-2">
              <Label htmlFor="edit-name">{m.name}</Label>
              <Input
                id="edit-name"
                value={editForm.name}
                onChange={(e) => setEditForm({ ...editForm, name: e.target.value })}
                required
              />
            </div>
            <div className="space-y-2">
              <Label htmlFor="edit-desc">{m.descriptionLabel}</Label>
              <Textarea
                id="edit-desc"
                rows={3}
                value={editForm.description}
                onChange={(e) => setEditForm({ ...editForm, description: e.target.value })}
              />
            </div>
            <div className="space-y-2">
              <Label htmlFor="edit-type">{m.type}</Label>
              <Select value={editForm.type} onValueChange={(v) => setEditForm({ ...editForm, type: v })}>
                <SelectTrigger id="edit-type">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="building">{types.building}</SelectItem>
                  <SelectItem value="infrastructure">{types.infrastructure}</SelectItem>
                  <SelectItem value="mechanical">{types.mechanical}</SelectItem>
                  <SelectItem value="electrical">{types.electrical}</SelectItem>
                  <SelectItem value="other">{types.other}</SelectItem>
                </SelectContent>
              </Select>
            </div>
            <DialogFooter>
              <Button type="button" variant="outline" onClick={() => setShowEditDialog(false)} disabled={saving}>
                {c.actions.cancel}
              </Button>
              <Button type="submit" disabled={saving}>
                {saving ? c.actions.saving : m.saveChanges}
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>

      <AlertDialog open={showDeleteConfirm} onOpenChange={setShowDeleteConfirm}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>{m.deleteTitle}</AlertDialogTitle>
            <AlertDialogDescription>
              {m.deleteText(project.name)}
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel disabled={deleting}>{c.actions.cancel}</AlertDialogCancel>
            <AlertDialogAction
              onClick={handleDelete}
              disabled={deleting}
              className="bg-destructive text-destructive-foreground hover:bg-destructive/90"
            >
              {deleting ? c.actions.deleting : m.deleteProject}
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </>
  )
}
