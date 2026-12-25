'use client'

import { PdfViewer, type PdfDocument } from '@/components/pdf-viewer'
import { useEffect, useState, useRef, useCallback, useMemo } from 'react'
import { useParams } from 'next/navigation'
import { useLoadingRouter } from '@/hooks/use-loading-router'
import { apiClient } from '@/lib/api-client'
import { DashboardNav } from '@/components/dashboard-nav'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Badge } from '@/components/ui/badge'
import { Skeleton } from '@/components/ui/skeleton'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs'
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
import { Label } from '@/components/ui/label'
import { Input } from '@/components/ui/input'
import { Textarea } from '@/components/ui/textarea'
import { useToast } from '@/hooks/use-toast'
import { FileDetailsTab } from '@/components/file-details-tab'
import { AnalysisProgress } from '@/components/analysis-progress'
import { AnalysisCoverage, FindingEvidence, FindingRule, checkLabel, type CheckCoverage } from '@/components/analysis-coverage'
import { Progress } from '@/components/ui/progress'
import { PageHeader } from '@/components/page-header'
import { BuildingDetails, type DeclaredDetails } from '@/components/building-details'
import { DrawingView } from '@/components/drawing-view'
import { RunRecord } from '@/components/run-record'
import { RunChanges } from '@/components/run-changes'
import { ChangesNeeded, RunRevision, type SubmissionReview } from '@/components/run-revision'
import { messages as revisionMessages } from '@/components/run-revision.messages'
import { SubmissionHistory } from '@/components/submission-history'
import type { RunInputs } from '@/lib/activity'
import { 
  ArrowLeft, 
  Upload, 
  FileText, 
  Play,
  Trash2,
  AlertCircle,
  CheckCircle2,
  Clock,
  FolderOpen,
  Calendar,
  BarChart3,
  Settings,
  History,
  Download,
  ExternalLink,
  RefreshCw,
  MapPin
} from 'lucide-react'
import Link from 'next/link'
import { useFormat, useLang, useMessages } from '@/lib/i18n'
import { common, label } from '@/lib/i18n/common'
import { messages } from './messages'
import { EmptyScene } from '@/components/landing/brick-scene'

interface Submission {
  id: string
  name: string
  description?: string
  building_type?: string
  status: string
  project_id?: string
  project_name?: string
  created_at: string
  files_count: number
  declared?: DeclaredDetails | null
  review?: SubmissionReview | null
}

interface AnalysisRun {
  id: string
  status: string
  findings_count?: number
  checks_completed: string[]
  coverage?: Record<string, CheckCoverage>
  inputs?: RunInputs | null
  started_by?: string | null
  outdated?: string[]
  error_message?: string
  created_at: string
}

interface Finding {
  id: string
  severity: string
  category: string
  title: string
  description: string
  status: string
  location?: string
  recommendation?: string
  metadata?: any
  created_at: string
}

export default function SubmissionDetailPage() {
  const params = useParams()
  const router = useLoadingRouter()
  const { toast } = useToast()
  const m = useMessages(messages)
  const rm = useMessages(revisionMessages)
  const c = useMessages(common)
  const fmt = useFormat()
  // A check's name in the current language, else the shared label
  const { lang } = useLang()
  const checkName = (key: string) => m.checks[key] ?? checkLabel(key, lang)
  
  const [submission, setSubmission] = useState<Submission | null>(null)
  const [files, setFiles] = useState<any[]>([])
  const [viewing, setViewing] = useState<PdfDocument | null>(null)
  const [analysisRuns, setAnalysisRuns] = useState<AnalysisRun[]>([])
  const [findings, setFindings] = useState<Finding[]>([])
  const [findingsRunId, setFindingsRunId] = useState<string | undefined>(undefined)
  // Findings and the drawing point at each other: a pin selects a finding, a finding shows its pin.
  const [selectedFinding, setSelectedFinding] = useState<string | null>(null)
  const [placedFindings, setPlacedFindings] = useState<Set<string>>(new Set())
  const [drawingFocus, setDrawingFocus] = useState(0)
  const [loading, setLoading] = useState(true)
  const [uploading, setUploading] = useState(false)
  const [analyzing, setAnalyzing] = useState(false)
  const pollingIntervalRef = useRef<NodeJS.Timeout | null>(null)
  const [lastAnalysisStatus, setLastAnalysisStatus] = useState<string | null>(null)
  const [error, setError] = useState('')
  const [runningAnalysisId, setRunningAnalysisId] = useState<string | null>(null)
  const [uploadedFilesState, setUploadedFilesState] = useState<{
    id: string
    name: string
    status: string
    uploadProgress?: number
    parsingStage?: string
    startTime?: number
    metadata?: any
  }[]>([])
  const uploadedFilesStateRef = useRef<typeof uploadedFilesState>([])
  const [isParsingFiles, setIsParsingFiles] = useState(false)
  const fileParsingIntervalRef = useRef<NodeJS.Timeout | null>(null)
  const [timerTick, setTimerTick] = useState(0)
  const [fileToDelete, setFileToDelete] = useState<{ id: string; filename: string } | null>(null)
  const [deleteDialogOpen, setDeleteDialogOpen] = useState(false)
  const [showDeleteSubmissionDialog, setShowDeleteSubmissionDialog] = useState(false)
  const [editForm, setEditForm] = useState({ name: '', description: '' })
  const [saving, setSaving] = useState(false)
  const [activeTab, setActiveTab] = useState('files')
  const [detailsFileId, setDetailsFileId] = useState<string | null>(null)

  // Keep ref in sync with latest uploadedFilesState every render
  useEffect(() => {
    uploadedFilesStateRef.current = uploadedFilesState
  })

  useEffect(() => {
    fetchSubmission()
    fetchFiles()
    fetchAnalysisRuns()
    
    // Cleanup polling on unmount
    return () => {
      if (pollingIntervalRef.current) {
        clearInterval(pollingIntervalRef.current)
      }
      if (fileParsingIntervalRef.current) {
        clearInterval(fileParsingIntervalRef.current)
      }
    }
  }, [params.id])

  // Auto-start polling when uploadedFilesState has files and we're marked as parsing
  useEffect(() => {
    if (isParsingFiles && uploadedFilesState.length > 0 && !fileParsingIntervalRef.current) {
      console.log('[Effect] Auto-starting polling for', uploadedFilesState.length, 'files')
      checkFileParsingStatus()
      const interval = setInterval(checkFileParsingStatus, 2000)
      fileParsingIntervalRef.current = interval
    }
  }, [uploadedFilesState.length, isParsingFiles])

  // Timer to update elapsed time display
  useEffect(() => {
    if (isParsingFiles && uploadedFilesState.length > 0) {
      const timer = setInterval(() => {
        setTimerTick(prev => prev + 1)
      }, 1000)
      return () => clearInterval(timer)
    }
  }, [isParsingFiles, uploadedFilesState.length])

  const fetchSubmission = async () => {
    try {
      const data = await apiClient.get<Submission>(`/submissions/${params.id}`)
      setSubmission(data)
      setEditForm({ name: data.name, description: data.description ?? '' })
    } catch (err: any) {
      console.error('Failed to fetch submission:', err)
      setError(err.response?.data?.detail || m.loadFailed)
    } finally {
      setLoading(false)
    }
  }

  const fetchFiles = async () => {
    try {
      console.log('[Fetch] Fetching files for submission:', params.id)
      const fetchedFiles = (await apiClient.get<any[]>(`/files?submission_id=${params.id}`)) || []
      console.log('[Fetch] Got', fetchedFiles.length, 'files')
      setFiles(fetchedFiles)
      
      // Check if any files are still processing and start polling if needed
      const processingFiles = fetchedFiles.filter((f: any) => {
        const status = f.file_metadata?.processing_status
        const isProcessing = !status || status === 'processing' || status === 'pending'
        console.log('[Fetch] File:', f.filename, '- status:', status, '- consider processing?:', isProcessing)
        return isProcessing
      })
      
      console.log('[Fetch] Found', processingFiles.length, 'files needing polling')
      
      if (processingFiles.length > 0 && !isParsingFiles) {
        // Initialize uploadedFilesState with processing files
        const processingState = processingFiles.map((f: any) => {
          const metadata = f.file_metadata || {}
          const processingStartedAt = metadata.processing_started_at
          
          console.log('[Fetch] Init file:', f.filename, {
            status: metadata.processing_status,
            started_at: processingStartedAt,
            created_at: f.created_at
          })
          
          return {
            id: f.id,
            name: f.filename,
            status: 'parsing',
            parsingStage: 'processing',
            // CRITICAL: Use processing_started_at from metadata, not created_at!
            startTime: processingStartedAt ? new Date(processingStartedAt).getTime() : new Date(f.created_at).getTime()
          }
        })
        
        console.log('[Fetch] Starting polling for', processingState.length, 'files')
        setUploadedFilesState(processingState)
        setIsParsingFiles(true)
        
        // The useEffect will automatically start polling once uploadedFilesState updates
        console.log('[Fetch] State updated, useEffect will trigger polling')
      } else {
        console.log('[Fetch] ✓ No polling needed - all files are complete')
      }
    } catch (err) {
      console.error('[Fetch] ❌ Failed to fetch files:', err)
    }
  }

  const fetchAnalysisRuns = async () => {
    try {
      const runs = (await apiClient.get<AnalysisRun[]>(`/analysis/submissions/${params.id}/runs`)) || []
      
      // Only update state if data has actually changed
      const hasChanged = JSON.stringify(runs) !== JSON.stringify(analysisRuns)
      if (hasChanged) {
        setAnalysisRuns(runs)
      }
      
      // Check if any run is in progress
      const runningRun = runs.find((r: AnalysisRun) => r.status === 'running')
      const latestRun = runs[0]
      
      if (runningRun) {
        // Only update states if the running analysis ID changed
        if (runningAnalysisId !== runningRun.id) {
          setRunningAnalysisId(runningRun.id)
        }
        if (!analyzing) {
          setAnalyzing(true)
        }
        startPolling()
      } else {
        // Check if analysis just completed
        if (lastAnalysisStatus === 'running' && latestRun?.status === 'completed') {
          toast({
            title: m.toast.analysisCompleteTitle,
            description: m.toast.analysisCompleteBody(latestRun.findings_count || 0),
          })
          fetchFindings(latestRun.id)
        } else if (lastAnalysisStatus === 'running' && latestRun?.status === 'failed') {
          toast({
            variant: "destructive",
            title: m.toast.analysisFailedTitle,
            description: m.toast.analysisFailedBody,
          })
        }
        
        setAnalyzing(false)
        setRunningAnalysisId(null)
        stopPolling()
        fetchSubmission()        // where the submission stands with its reviewer may have changed
      }
      
      // Update last status
      if (latestRun) {
        setLastAnalysisStatus(latestRun.status)
      }
      
      // Fetch findings from latest completed run
      const completedRun = runs.find((r: AnalysisRun) => r.status === 'completed')
      if (completedRun && !runningRun) {
        fetchFindings(completedRun.id)
      }
    } catch (err) {
      console.error('Failed to fetch analysis runs:', err)
      // Stop polling on error to prevent infinite error loop
      stopPolling()
      setAnalyzing(false)
    }
  }

  const startPolling = () => {
    // Don't start if already polling
    if (pollingIntervalRef.current) return
    
    const interval = setInterval(() => {
      fetchAnalysisRuns()
    }, 5000) // Poll every 5 seconds
    
    pollingIntervalRef.current = interval
  }

  const stopPolling = () => {
    if (pollingIntervalRef.current) {
      clearInterval(pollingIntervalRef.current)
      pollingIntervalRef.current = null
    }
  }

  const fetchFindings = async (analysisRunId?: string) => {
    try {
      const qs = analysisRunId ? `?analysis_run_id=${analysisRunId}` : ''
      const data = (await apiClient.get<Finding[]>(`/analysis/submissions/${params.id}/findings${qs}`)) || []
      setFindings(Array.isArray(data) ? data : [])
      setFindingsRunId(analysisRunId)
    } catch (err) {
      console.error('Failed to fetch findings:', err)
    }
  }

  const handleStartAnalysis = async () => {
    setAnalyzing(true)
    try {
      await apiClient.post('/analysis/start', { submission_id: params.id })

      toast({
        title: m.toast.analysisStartedTitle,
        description: m.toast.analysisStartedBody,
      })
      
      // Start polling for updates
      startPolling()
      
      // Fetch initial status
      setTimeout(() => {
        fetchAnalysisRuns()
      }, 2000)
    } catch (error: any) {
      console.error('Failed to start analysis:', error)
      toast({
        variant: "destructive",
        title: m.toast.analysisFailedTitle,
        description: error.response?.data?.detail || m.toast.analysisStartFailed,
      })
      setAnalyzing(false)
    }
  }

  const retryFileProcessing = async (fileId: string) => {
    try {
      await apiClient.post(`/files/${fileId}/retry`, {})
      
      toast({
        title: m.toast.processingRestartedTitle,
        description: m.toast.processingRestartedBody,
      })
      
      // Update file state to show it's being retried
      setUploadedFilesState(prev => prev.map(f => 
        f.id === fileId 
          ? { ...f, status: 'parsing', parsingStage: 'queued', startTime: Date.now() }
          : f
      ))
      
      // Restart polling if not already running
      if (!fileParsingIntervalRef.current) {
        checkFileParsingStatus()
        const interval = setInterval(checkFileParsingStatus, 2000)
        fileParsingIntervalRef.current = interval
        setIsParsingFiles(true)
      }
    } catch (error: any) {
      console.error('Failed to retry file processing:', error)
      toast({
        variant: "destructive",
        title: m.toast.retryFailedTitle,
        description: error.response?.data?.detail || m.toast.retryFailedBody,
      })
    }
  }

  const checkFileParsingStatus = async () => {
    if (uploadedFilesStateRef.current.length === 0) {
      console.log('[Progress] Skipping check - files:', uploadedFilesStateRef.current.length)
      return
    }

    try {
      console.log('[Progress] ============ POLLING CYCLE START ============')
      console.log('[Progress] Checking', uploadedFilesStateRef.current.length, 'files')
      console.log('[Progress] Current state:', uploadedFilesStateRef.current.map(f => ({ 
        name: f.name, 
        status: f.status, 
        startTime: f.startTime,
        elapsed: f.startTime ? ((Date.now() - f.startTime) / 1000).toFixed(1) + 's' : 'no startTime'
      })))
      
      // Use the processing-status endpoint for better performance
      const data = await apiClient.get<any>(`/submissions/${params.id}/processing-status`)
      
      console.log('[Progress] API Response:', {
        totalFiles: data.files?.length,
        overall: data.overall_status,
        files: data.files?.map((f: any) => ({ 
          filename: f.filename, 
          status: f.processing_status,
          started_at: f.processing_started_at,
          completed_at: f.processing_completed_at
        }))
      })
      
      if (!data.files || data.files.length === 0) {
        console.warn('[Progress] ❌ No files in server response')
        return
      }

      const updatedFiles = [...uploadedFilesStateRef.current]
      let allDone = true
      let anyUpdated = false

      for (let i = 0; i < updatedFiles.length; i++) {
        // Find matching file in response
        const serverFile = data.files.find((sf: any) => sf.file_id === updatedFiles[i].id)
        
        if (!serverFile) {
          console.warn('[Progress] ❌ File not found in server response:', updatedFiles[i].name, updatedFiles[i].id)
          allDone = false
          continue
        }
        
        const status = serverFile.processing_status
        const oldStatus = updatedFiles[i].status
        console.log('[Progress] 📄', updatedFiles[i].name)
        console.log('[Progress]    → Server status:', status)
        console.log('[Progress]    → Current UI status:', oldStatus)
        console.log('[Progress]    → Server started_at:', serverFile.processing_started_at)
        console.log('[Progress]    → Server completed_at:', serverFile.processing_completed_at)
        
        // CRITICAL FIX: Get processing start time from server metadata (not file creation time!)
        if (!updatedFiles[i].startTime && serverFile.processing_started_at) {
          const newStartTime = new Date(serverFile.processing_started_at).getTime()
          updatedFiles[i].startTime = newStartTime
          console.log('[Progress]    → Set startTime from server:', newStartTime, '(', new Date(newStartTime).toISOString(), ')')
        }
        
        if (status === 'completed' || status === 'partial') {
          if (oldStatus !== 'completed') {
            updatedFiles[i].status = 'completed'
            updatedFiles[i].parsingStage = 'completed'
            updatedFiles[i].metadata = serverFile
            anyUpdated = true
            console.log('[Progress] ✓ File completed:', updatedFiles[i].name)
          }
        } else if (status === 'failed') {
          if (oldStatus !== 'failed') {
            updatedFiles[i].status = 'failed'
            updatedFiles[i].parsingStage = 'failed'
            updatedFiles[i].metadata = serverFile
            anyUpdated = true
            console.log('[Progress] ✗ File failed:', updatedFiles[i].name)
          }
        } else if (status === 'processing') {
          // Calculate elapsed time from processing start (not creation!)
          const startTime = updatedFiles[i].startTime || Date.now()
          const elapsed = (Date.now() - startTime) / 1000
          console.log('[Progress] File processing, elapsed:', elapsed.toFixed(1), 's')
          
          // Detect stuck files (processing for > 5 minutes = 300 seconds)
          if (elapsed > 300) {
            if (oldStatus !== 'stuck') {
              updatedFiles[i].status = 'stuck'
              updatedFiles[i].parsingStage = 'stuck'
              anyUpdated = true
              console.warn('[Progress] ⚠ File appears stuck after', elapsed.toFixed(0), 's')
            }
          } else {
            // Update stage based on elapsed time
            let newStage = 'processing'
            if (elapsed < 5) {
              newStage = 'starting'
            } else if (elapsed < 40) {
              newStage = 'translating'
            } else {
              newStage = 'extracting'
            }
            
            if (updatedFiles[i].parsingStage !== newStage || updatedFiles[i].status !== 'parsing') {
              updatedFiles[i].parsingStage = newStage
              updatedFiles[i].status = 'parsing'
              anyUpdated = true
            }
          }
          
          if (updatedFiles[i].status !== 'stuck') {
            allDone = false
          }
        } else if (status === 'pending') {
          if (oldStatus !== 'parsing' || updatedFiles[i].parsingStage !== 'queued') {
            updatedFiles[i].status = 'parsing'
            updatedFiles[i].parsingStage = 'queued'
            // Set startTime when pending to track total time
            if (!updatedFiles[i].startTime) {
              updatedFiles[i].startTime = Date.now()
            }
            anyUpdated = true
          }
          allDone = false
        } else {
          // Unknown status
          console.warn('[Progress] Unknown status:', status)
          updatedFiles[i].status = 'parsing'
          updatedFiles[i].parsingStage = 'processing'
          allDone = false
        }
      }
  
      console.log('[Progress] Status check complete - anyUpdated:', anyUpdated, ', allDone:', allDone)
      
      if (anyUpdated) {
        console.log('[Progress] 🔄 Updating state with new file statuses')
        console.log('[Progress] New state:', updatedFiles.map(f => ({ name: f.name, status: f.status, stage: f.parsingStage })))
        setUploadedFilesState(updatedFiles)
      } else {
        console.log('[Progress] ⏭️  No updates needed, skipping state change')
      }

      // Stop polling if all files are processed
      if (allDone) {
        console.log('[Progress] ✅ All files done, stopping polling')
        if (fileParsingIntervalRef.current) {
          clearInterval(fileParsingIntervalRef.current)
          fileParsingIntervalRef.current = null
        }
        setIsParsingFiles(false)

        // Show toast notification
        const successCount = updatedFiles.filter(f => f.status === 'completed').length
        const failedCount = updatedFiles.filter(f => f.status === 'failed').length
        
        if (failedCount === 0) {
          toast({
            title: m.toast.filesProcessedTitle,
            description: m.toast.filesProcessedBody(successCount),
          })
        } else if (successCount === 0) {
          toast({
            variant: "destructive",
            title: m.toast.processingFailedTitle,
            description: m.toast.processingFailedBody(failedCount),
          })
        } else {
          toast({
            title: m.toast.processingPartialTitle,
            description: m.toast.processingPartialBody(successCount, failedCount),
          })
        }
        
        // Refresh the file list to show updated files below
        console.log('[Progress] 🔄 Refreshing file list')
        await fetchFiles()
      }
      
      console.log('[Progress] ============ POLLING CYCLE END ============')
    } catch (error) {
      console.error('[Progress] ❌ Failed to check parsing status:', error)
      // Continue polling even on error
    }
  }

  // A drawing's revision takes its place; the earlier file stays in the record
  const handleReplaceFile = async (e: React.ChangeEvent<HTMLInputElement>, replacing: { id: string; filename: string }) => {
    const picked = e.target.files?.[0]
    e.target.value = ''
    if (!picked) return
    const formData = new FormData()
    formData.append('file', picked)
    formData.append('submission_id', params.id as string)
    formData.append('replaces', replacing.id)
    setUploading(true)
    try {
      await apiClient.post<any>('/files/upload', formData, { headers: { 'Content-Type': 'multipart/form-data' } })
      toast({ title: rm.replaced, description: rm.replacedBody(replacing.filename) })
      await Promise.all([fetchFiles(), fetchSubmission()])
    } catch (err: any) {
      toast({ title: rm.replaceFailed, description: err.response?.data?.detail, variant: 'destructive' })
    } finally {
      setUploading(false)
    }
  }

  const handleFileUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const selectedFiles = e.target.files
    if (!selectedFiles || selectedFiles.length === 0) return

    console.log('[Upload] Starting upload of', selectedFiles.length, 'files')
    setUploading(true)
    setIsParsingFiles(true)
    
    try {
      const uploaded: {
        id: string
        name: string
        status: string
        uploadProgress?: number
        parsingStage?: string
        startTime?: number
        metadata?: any
      }[] = []
      
      for (let i = 0; i < selectedFiles.length; i++) {
        const file = selectedFiles[i]
        const startTime = Date.now()
        
        console.log('[Upload] Uploading file', i + 1, '/', selectedFiles.length, ':', file.name)
        
        // Add file to uploaded list with uploading status
        const fileEntry: (typeof uploadedFilesState)[number] = {
          id: `temp-${i}`,
          name: file.name,
          status: 'uploading',
          uploadProgress: 0,
          startTime
        }
        uploaded.push(fileEntry)
        setUploadedFilesState([...uploaded])
        
        const formData = new FormData()
        formData.append('file', file)
        formData.append('submission_id', params.id as string)

        try {
          // Simulate upload progress
          const progressInterval = setInterval(() => {
            setUploadedFilesState(prev => prev.map(f => 
              f.name === file.name && f.status === 'uploading'
                ? { ...f, uploadProgress: Math.min((f.uploadProgress || 0) + 10, 90) }
                : f
            ))
          }, 200)
          
          const uploadedFile = await apiClient.post<any>('/files/upload', formData, {
            headers: { 'Content-Type': 'multipart/form-data' }
          })
          
          clearInterval(progressInterval)
          console.log('[Upload] File uploaded successfully, ID:', uploadedFile.id)
          
          fileEntry.id = uploadedFile.id
          fileEntry.status = 'parsing'
          fileEntry.uploadProgress = 100
          fileEntry.parsingStage = 'queued'
          uploaded[i] = fileEntry
          setUploadedFilesState([...uploaded])
        } catch (error) {
          console.error(`[Upload] ❌ Failed to upload ${file.name}:`, error)
          fileEntry.status = 'failed'
          fileEntry.uploadProgress = 0
          uploaded[i] = fileEntry
          setUploadedFilesState([...uploaded])
        }
      }
      
      setUploading(false)
      
      console.log('[Upload] ✓ Upload complete -', uploaded.length, 'files ready for polling')
      console.log('[Upload] Files:', uploaded.map(f => ({ id: f.id, name: f.name, status: f.status })))
      console.log('[Upload] State will trigger polling via useEffect')
      
      // Clear the file input
      e.target.value = ''
      
      // The useEffect will automatically start polling once uploadedFilesState updates
      
      toast({
        title: m.toast.filesUploadedTitle,
        description: m.toast.filesUploadedBody(selectedFiles.length),
      })
    } catch (error) {
      console.error('Upload failed:', error)
      toast({
        variant: "destructive",
        title: m.toast.uploadFailedTitle,
        description: m.toast.uploadFailedBody,
      })
      setUploading(false)
      setIsParsingFiles(false)
    }
  }

  const handleDelete = async () => {
    if (!submission) return
    try {
      await apiClient.delete(`/submissions/${submission.id}`)
      router.push('/submissions')
    } catch (err: any) {
      toast({ variant: 'destructive', title: m.toast.deleteFailedTitle, description: err.response?.data?.detail || m.toast.deleteSubmissionFailed })
    }
  }

  const handleUpdateSubmission = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!submission) return
    setSaving(true)
    try {
      const updated = await apiClient.put<Submission>(`/submissions/${submission.id}`, {
        name: editForm.name,
        description: editForm.description || undefined,
      })
      setSubmission(updated)
      toast({ title: m.toast.savedTitle, description: m.toast.savedBody })
    } catch (err: any) {
      toast({ variant: 'destructive', title: m.toast.saveFailedTitle, description: err.response?.data?.detail || m.toast.saveFailedBody })
    } finally {
      setSaving(false)
    }
  }

  const handleDownloadFile = async (fileId: string, filename: string) => {
    try {
      await apiClient.downloadFile(`/files/${fileId}/download`, filename)
    } catch (err: any) {
      toast({
        variant: "destructive",
        title: m.toast.downloadFailedTitle,
        description: err.response?.data?.detail || m.toast.downloadFailedBody,
      })
    }
  }

  const handleOpenFile = async (fileId: string, filename: string = '') => {
    // A PDF is read here, in the app; anything else opens the way the browser handles it
    if (filename.toLowerCase().endsWith('.pdf')) {
      setViewing({ src: `/files/${fileId}/download`, title: filename, subtitle: submission?.name, filename })
      return
    }
    try {
      await apiClient.openFileInNewTab(`/files/${fileId}/download`)
    } catch (err: any) {
      toast({
        variant: "destructive",
        title: m.toast.cannotOpenTitle,
        description: err.response?.data?.detail || m.toast.cannotOpenBody,
      })
    }
  }

  const handleDeleteFile = async (fileId: string, filename: string) => {
    try {
      await apiClient.delete(`/files/${fileId}`)
      toast({
        title: m.toast.fileDeletedTitle,
        description: m.toast.fileDeletedBody(filename),
      })
      setDeleteDialogOpen(false)
      setFileToDelete(null)
      await fetchFiles()
    } catch (err: any) {
      toast({
        variant: "destructive",
        title: m.toast.deleteFailedTitle,
        description: err.response?.data?.detail || m.toast.deleteFileFailed,
      })
    }
  }


  if (loading) {
    return (
      <>
        <DashboardNav />
        <div className="assemble flex-1 px-4 pb-14 pt-7 sm:px-8 container">
          <Skeleton className="h-10 w-64 mb-6" />
          <Skeleton className="h-96" />
        </div>
      </>
    )
  }

  if (error || !submission) {
    return (
      <>
        <DashboardNav />
        <div className="assemble flex-1 px-4 pb-14 pt-7 sm:px-8 container">
          <div className="rounded-md border border-destructive/30 bg-destructive/5 p-6 text-center max-w-md">
            <AlertCircle className="h-8 w-8 text-destructive mx-auto mb-3" />
            <p className="text-sm text-destructive mb-4">{error || m.notFound}</p>
            <Button asChild variant="outline">
              <Link href="/submissions">{m.backToSubmissions}</Link>
            </Button>
          </div>
        </div>
      </>
    )
  }

  return (
    <>
      <DashboardNav />
      <div className="assemble flex-1 space-y-6 px-4 pb-14 pt-7 sm:px-8 container max-w-7xl">
        {/* Hero Section */}
        <PageHeader
          title={submission.name}
          description={submission.description || undefined}
          actions={
            <div className="flex items-center gap-2">
              <Button variant="ghost" size="sm" asChild className="-ml-2">
                <Link href="/submissions">
                  <ArrowLeft className="h-4 w-4 mr-1" />
                  {c.actions.back}
                </Link>
              </Button>
              <Button variant="ghost" size="icon" onClick={() => setShowDeleteSubmissionDialog(true)}>
                <Trash2 className="h-4 w-4" />
              </Button>
            </div>
          }
        />

        {/* Meta row */}
        <div className="flex items-center gap-2 flex-wrap -mt-4">
          <Badge variant="secondary">{label(c.status, submission.status)}</Badge>
          {submission.building_type && (
            <Badge variant="outline">{submission.building_type}</Badge>
          )}
          {submission.project_name && (
            <Badge variant="outline">
              <FolderOpen className="h-3 w-3 mr-1" />
              {submission.project_name}
            </Badge>
          )}
          <span className="ml-auto flex items-center gap-1 text-sm text-muted-foreground">
            <Calendar className="h-3.5 w-3.5" />
            {fmt.ago(submission.created_at)}
          </span>
        </div>

        <ChangesNeeded submissionId={submission.id} review={submission.review} />

        {/* Stats Cards */}
        <div className="grid gap-4 md:grid-cols-4">
          <Card>
            <CardHeader className="flex flex-row items-center justify-between pb-2">
              <CardTitle className="text-sm font-medium text-muted-foreground">{m.files}</CardTitle>
              <FileText className="h-4 w-4 text-muted-foreground" />
            </CardHeader>
            <CardContent>
              <div className="text-3xl font-bold">{submission.files_count}</div>
              <p className="text-xs text-muted-foreground mt-1">{m.cadFilesUploaded}</p>
            </CardContent>
          </Card>

          <Card>
            <CardHeader className="flex flex-row items-center justify-between pb-2">
              <CardTitle className="text-sm font-medium text-muted-foreground">{m.analyses}</CardTitle>
              <BarChart3 className="h-4 w-4 text-muted-foreground" />
            </CardHeader>
            <CardContent>
              <div className="text-3xl font-bold">{analysisRuns.length}</div>
              <p className="text-xs text-muted-foreground mt-1">{m.completedCount(analysisRuns.filter(r => r.status === 'completed').length)}</p>
            </CardContent>
          </Card>

          <Card>
            <CardHeader className="flex flex-row items-center justify-between pb-2">
              <CardTitle className="text-sm font-medium text-muted-foreground">{m.findings}</CardTitle>
              <AlertCircle className="h-4 w-4 text-muted-foreground" />
            </CardHeader>
            <CardContent>
              <div className="text-3xl font-bold">{findings.length}</div>
              <p className="text-xs text-muted-foreground mt-1">{m.criticalCount(findings.filter(f => f.severity === 'critical').length)}</p>
            </CardContent>
          </Card>

          <Card>
            <CardHeader className="flex flex-row items-center justify-between pb-2">
              <CardTitle className="text-sm font-medium text-muted-foreground">{m.status}</CardTitle>
              {submission.status === 'completed' ? (
                <CheckCircle2 className="h-4 w-4 text-muted-foreground" />
              ) : (
                <Clock className="h-4 w-4 text-muted-foreground" />
              )}
            </CardHeader>
            <CardContent>
              <div className="text-2xl font-bold capitalize">{label(c.status, submission.status)}</div>
              <p className="text-xs text-muted-foreground mt-1">{submission.building_type || m.typeNotSpecified}</p>
            </CardContent>
          </Card>
        </div>

        {/* Tabs */}
        <Tabs value={activeTab} onValueChange={setActiveTab} className="space-y-6">
          <div>
            <TabsList className="w-full">
              <TabsTrigger
                value="files"
                className="flex-1"
              >
                <FileText className="h-4 w-4" />
                {m.tabs.files}
                <span className="rounded-[3px] bg-muted px-1.5 py-0.5 text-xs font-semibold tabular-nums">{files.length}</span>
              </TabsTrigger>
              <TabsTrigger
                value="details"
                className="flex-1"
              >
                <BarChart3 className="h-4 w-4" />
                {m.tabs.details}
              </TabsTrigger>
              <TabsTrigger
                value="analysis"
                className="flex-1"
              >
                <Play className="h-4 w-4" />
                {m.tabs.analysis}
                {analysisRuns.length > 0 && (
                  <span className="rounded-[3px] bg-muted px-1.5 py-0.5 text-xs font-semibold tabular-nums">{analysisRuns.length}</span>
                )}
                {findings.length > 0 && (
                  <span className="rounded-[3px] bg-destructive/10 text-destructive px-1.5 py-0.5 text-xs font-semibold tabular-nums">{findings.length}</span>
                )}
              </TabsTrigger>
              <TabsTrigger
                value="settings"
                className="flex-1"
              >
                <Settings className="h-4 w-4" />
                {m.tabs.settings}
              </TabsTrigger>
              <TabsTrigger value="history" className="flex-1">
                <History className="h-4 w-4" />
                {m.tabs.history}
              </TabsTrigger>
            </TabsList>
          </div>

          <TabsContent value="files" className="space-y-4">
            <Card className="border-2">
              <CardHeader className="border-b">
                <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
                  <div>
                    <CardTitle className="flex items-center gap-2">
                      <FileText className="h-5 w-5 text-muted-foreground" />
                      {m.uploadedFiles}
                    </CardTitle>
                    <CardDescription>
                      {m.uploadedFilesDescription}
                    </CardDescription>
                  </div>
                  <div>
                    <input
                      type="file"
                      id="file-upload-button"
                      multiple
                      accept=".dwg,.dxf,.ifc,.pdf"
                      onChange={handleFileUpload}
                      className="hidden"
                      disabled={uploading || isParsingFiles}
                    />
                    <Button asChild disabled={uploading || isParsingFiles} className="">
                      <label htmlFor="file-upload-button" className={uploading || isParsingFiles ? 'cursor-not-allowed' : 'cursor-pointer'}>
                        <Upload className="mr-2 h-4 w-4" />
                        {uploading ? m.uploading : isParsingFiles ? m.processing : m.uploadFiles}
                      </label>
                    </Button>
                  </div>
                </div>
              </CardHeader>
              <CardContent className="pt-6">
                {/* File Parsing Progress */}
                {uploadedFilesState.length > 0 && isParsingFiles && (
                  <Card className="mb-6 border-2 border-border bg-muted/30">
                    <CardHeader className="pb-3">
                      <CardTitle className="flex items-center gap-2">
                        <Clock className="h-5 w-5 animate-spin text-primary" />
                        {m.processingFiles}
                      </CardTitle>
                      <CardDescription>
                        {m.processingFilesDescription}
                      </CardDescription>
                    </CardHeader>
                    <CardContent>
                      <div className="space-y-4">
                        {uploadedFilesState.map((file, index) => {
                          const elapsedSeconds = file.startTime ? Math.floor((Date.now() - file.startTime) / 1000) : 0
                          const elapsedDisplay = elapsedSeconds > 0 ? `${elapsedSeconds}s` : '0s'
                          
                          return (
                            <div key={index} className="rounded-lg border bg-card p-4 space-y-3">
                              <div className="flex items-start gap-3">
                                <FileText className="h-5 w-5 text-muted-foreground flex-shrink-0 mt-0.5" />
                                <div className="flex-1 min-w-0 space-y-2">
                                  <div className="flex items-center justify-between gap-2">
                                    <p className="text-sm font-medium truncate">{file.name}</p>
                                    <div className="flex items-center gap-2 flex-shrink-0">
                                      {file.status === 'uploading' && (
                                        <span className="text-xs text-muted-foreground">{m.uploading}</span>
                                      )}
                                      {file.status === 'parsing' && (
                                        <div className="flex items-center gap-1.5 text-xs text-muted-foreground">
                                          <Clock className="h-3 w-3" />
                                          {elapsedDisplay}
                                        </div>
                                      )}
                                      {file.status === 'stuck' && (
                                        <div className="flex items-center gap-1.5 text-xs text-warning">
                                          <AlertCircle className="h-3 w-3" />
                                          {elapsedDisplay}
                                        </div>
                                      )}
                                      <div className="flex-shrink-0">
                                        {(file.status === 'uploading' || file.status === 'parsing') && (
                                          <Clock className="h-4 w-4 animate-spin text-primary" />
                                        )}
                                        {file.status === 'stuck' && (
                                          <AlertCircle className="h-4 w-4 text-warning" />
                                        )}
                                        {file.status === 'completed' && (
                                          <CheckCircle2 className="h-4 w-4 text-success" />
                                        )}
                                        {file.status === 'failed' && (
                                          <AlertCircle className="h-4 w-4 text-destructive" />
                                        )}
                                      </div>
                                    </div>
                                  </div>
                                  
                                  {/* Upload Progress Bar */}
                                  {file.status === 'uploading' && (
                                    <div className="space-y-1">
                                      <Progress value={file.uploadProgress || 0} className="h-2" />
                                      <p className="text-xs text-muted-foreground">
                                        {m.percentUploaded(file.uploadProgress || 0)}
                                      </p>
                                    </div>
                                  )}
                                  
                                  {/* Parsing Status with Progress Indicator */}
                                  {file.status === 'parsing' && (
                                    <div className="space-y-2">
                                      {/* Animated progress bar */}
                                      <div className="flex items-center gap-2">
                                        <div className="h-2 flex-1 bg-muted rounded-[3px] overflow-hidden relative">
                                          <div 
                                            className="brick-seams h-full rounded-[1px] absolute inset-0 bg-plate animate-indeterminate"
                                          />
                                        </div>
                                      </div>
                                      {/* Stage description */}
                                      <div className="flex items-start gap-2">
                                        <div className="flex-1">
                                          <p className="text-xs text-primary font-medium">
                                            {m.stages[file.parsingStage || 'processing']}
                                          </p>
                                          {file.parsingStage === 'translating' && (
                                            <p className="text-xs text-muted-foreground mt-0.5">
                                              {m.translatingHint}
                                            </p>
                                          )}
                                          {file.parsingStage === 'extracting' && (
                                            <p className="text-xs text-muted-foreground mt-0.5">
                                              {m.extractingHint}
                                            </p>
                                          )}
                                        </div>
                                      </div>
                                    </div>
                                  )}
                                  
                                  {/* Stuck File Status with Retry Button */}
                                  {file.status === 'stuck' && (
                                    <div className="space-y-3">
                                        <div className="flex items-start gap-2">
                                        <AlertCircle className="h-4 w-4 text-muted-foreground flex-shrink-0 mt-0.5" />
                                        <div className="flex-1">
                                          <p className="text-sm text-muted-foreground font-medium">
                                            {file.parsingStage ? m.stages[file.parsingStage] : m.stuckFallback}
                                          </p>
                                          <p className="text-xs text-muted-foreground mt-1">
                                            {m.stuckHint}
                                          </p>
                                        </div>
                                      </div>
                                      <Button
                                        size="sm"
                                        variant="outline"
                                        onClick={() => retryFileProcessing(file.id)}
                                        className="w-full"
                                      >
                                        <RefreshCw className="h-3 w-3 mr-2" />
                                        {m.retryProcessing}
                                      </Button>
                                    </div>
                                  )}
                                  
                                  {/* Completion Status */}
                                  {file.status === 'completed' && file.metadata && (
                                    <p className="text-xs text-success font-medium">
                                      {m.parsed(file.metadata.processing_status === 'partial', elapsedSeconds > 0 ? elapsedDisplay : null)}
                                    </p>
                                  )}
                                  
                                  {/* Error Status */}
                                  {file.status === 'failed' && (
                                    <p className="text-xs text-destructive font-medium">
                                      {m.fileFailed(file.metadata?.message)}
                                    </p>
                                  )}
                                </div>
                              </div>
                            </div>
                          )
                        })}
                      </div>
                    </CardContent>
                  </Card>
                )}
                
                {files.length === 0 ? (
                  <div className="well p-12">
                    <EmptyScene />
                    <FileText className="h-8 w-8 text-muted-foreground mx-auto mb-3" />
                    <h3 className="text-sm font-semibold mb-1">{m.noFilesTitle}</h3>
                    <p className="text-muted-foreground mb-4 text-sm max-w-md mx-auto">
                      {m.noFilesBody}
                    </p>
                    <input
                      type="file"
                      id="file-upload-first"
                      multiple
                      accept=".dwg,.dxf,.ifc,.pdf"
                      onChange={handleFileUpload}
                      className="hidden"
                    />
                    <Button asChild disabled={uploading || isParsingFiles} size="lg">
                      <label htmlFor="file-upload-first" className={uploading || isParsingFiles ? 'cursor-not-allowed' : 'cursor-pointer'}>
                        <Upload className="mr-2 h-5 w-5" />
                        {uploading ? m.uploading : isParsingFiles ? m.processing : m.uploadFirstFile}
                      </label>
                    </Button>
                  </div>
                ) : (
                  <div className="grid gap-3">
                    {files.map((file, index) => (
                      <div
                        key={file.id}
                        className="group flex flex-wrap items-center justify-between gap-x-3 gap-y-2 p-4 rounded-lg border-2 border-transparent hover:border-primary/30 hover:bg-primary/5 transition-all duration-200"
                      >
                        <div
                          className="flex min-w-0 basis-full items-center gap-4 cursor-pointer sm:flex-1 sm:basis-0"
                          onClick={() => { setDetailsFileId(file.id); setActiveTab('details') }}
                        >
                          <div className="p-2 bg-primary/10 rounded-lg group-hover:bg-primary/20 transition-colors">
                            <FileText className="h-6 w-6 text-primary" />
                          </div>
                          <div className="min-w-0 flex-1">
                            <p className="break-words font-semibold text-base group-hover:text-primary transition-colors">
                              {file.filename}
                            </p>
                            <div className="flex flex-wrap items-center gap-x-4 gap-y-1 mt-1">
                              <p className="whitespace-nowrap text-sm text-muted-foreground">
                                {fmt.bytes(file.size)}
                              </p>
                              <Badge 
                                variant={file.status === 'completed' ? 'default' : 'secondary'}
                                className="text-xs"
                              >
                                {label(c.status, file.status)}
                              </Badge>
                              {file.revision > 1 && (
                                <Badge variant="outline" className="text-xs">
                                  {rm.revision(file.revision)}
                                </Badge>
                              )}
                            </div>
                          </div>
                        </div>
                        <div className="flex items-center gap-2 transition-opacity focus-within:opacity-100 sm:opacity-0 sm:group-hover:opacity-100">
                          <Button 
                            variant="ghost" 
                            size="icon"
                            className="hover:bg-primary/20 hover:text-primary"
                            onClick={() => handleDownloadFile(file.id, file.filename)}
                            title={m.downloadFile}
                          >
                            <Download className="h-4 w-4" />
                          </Button>
                          <Button 
                            variant="ghost" 
                            size="icon"
                            className="hover:bg-primary/20 hover:text-primary"
                            onClick={() => handleOpenFile(file.id, file.filename)}
                            title={file.filename?.toLowerCase().endsWith('.pdf') ? m.viewFile : m.openFile}
                          >
                            <ExternalLink className="h-4 w-4" />
                          </Button>
                          <Button
                            variant="ghost"
                            size="icon"
                            className="hover:bg-primary/20 hover:text-primary"
                            disabled={uploading || isParsingFiles}
                            onClick={() => document.getElementById(`replace-${file.id}`)?.click()}
                            title={rm.replace}
                            aria-label={`${rm.replace}: ${file.filename}`}
                          >
                            <RefreshCw className="h-4 w-4" />
                          </Button>
                          <input
                            id={`replace-${file.id}`}
                            type="file"
                            accept=".dwg,.dxf,.ifc,.pdf"
                            onChange={(e) => handleReplaceFile(e, { id: file.id, filename: file.filename })}
                            className="hidden"
                            aria-label={`${rm.replace}: ${file.filename}`}
                            tabIndex={-1}
                          />
                          <Button 
                            variant="ghost" 
                            size="icon"
                            className="hover:bg-destructive/20 hover:text-destructive"
                            onClick={() => {
                              setFileToDelete({ id: file.id, filename: file.filename })
                              setDeleteDialogOpen(true)
                            }}
                            title={m.deleteFileTooltip}
                          >
                            <Trash2 className="h-4 w-4" />
                          </Button>
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </CardContent>
            </Card>
          </TabsContent>
          <TabsContent value="details" className="space-y-4">
            <FileDetailsTab profile={(submission as any)?.profile} files={files} initialFileId={detailsFileId} />
          </TabsContent>
          <TabsContent value="analysis" className="space-y-6">
            {submission && (
              <BuildingDetails
                submissionId={submission.id}
                declared={submission.declared}
                onSaved={(updated) => setSubmission(updated)}
              />
            )}
            {/* Analysis in Progress Banner */}
            {runningAnalysisId && (
              <Card className="border-2 border-border bg-muted/30">
                <CardContent className="pt-6">
                  <div className="flex items-center gap-4">
                    <Clock className="h-6 w-6 text-primary animate-spin shrink-0" />
                    <div className="flex-1">
                      <h3 className="text-sm font-semibold">{m.analysisInProgress}</h3>
                      <p className="text-sm text-muted-foreground mt-0.5">
                        {m.analysisInProgressBody}
                      </p>
                    </div>
                  </div>
                </CardContent>
              </Card>
            )}

            {/* Analysis Stats — compact inline bar */}
            {analysisRuns.length > 0 && findings.length > 0 && !analyzing && (() => {
              const critical = findings.filter(f => f.severity === 'critical').length
              const warnings = findings.filter(f => f.severity === 'warning').length
              const info = findings.filter(f => f.severity === 'info').length
              return (
                <div className="grid grid-cols-2 gap-px rounded-lg border bg-border overflow-hidden [&>*]:bg-muted sm:flex sm:items-stretch sm:gap-0 sm:divide-x sm:divide-border sm:bg-muted/30 sm:[&>*]:bg-transparent">
                  <div className="flex items-center gap-3 px-5 py-3 flex-1">
                    <BarChart3 className="h-4 w-4 text-muted-foreground shrink-0" />
                    <div>
                      <p className="text-xl font-bold leading-none">{findings.length}</p>
                      <p className="text-[11px] text-muted-foreground mt-0.5">{m.totalFindings}</p>
                    </div>
                  </div>
                  <div className="flex items-center gap-3 px-5 py-3 flex-1">
                    <AlertCircle className="h-4 w-4 text-destructive shrink-0" />
                    <div>
                      <p className={`text-xl font-bold leading-none ${critical > 0 ? 'text-destructive' : 'text-muted-foreground'}`}>{critical}</p>
                      <p className="text-[11px] text-muted-foreground mt-0.5">{c.severity.critical}</p>
                    </div>
                  </div>
                  <div className="flex items-center gap-3 px-5 py-3 flex-1">
                    <AlertCircle className="h-4 w-4 text-warning shrink-0" />
                    <div>
                      <p className={`text-xl font-bold leading-none ${warnings > 0 ? 'text-warning' : 'text-muted-foreground'}`}>{warnings}</p>
                      <p className="text-[11px] text-muted-foreground mt-0.5">{m.warnings}</p>
                    </div>
                  </div>
                  <div className="flex items-center gap-3 px-5 py-3 flex-1">
                    <CheckCircle2 className="h-4 w-4 text-info shrink-0" />
                    <div>
                      <p className={`text-xl font-bold leading-none ${info > 0 ? 'text-info' : 'text-muted-foreground'}`}>{info}</p>
                      <p className="text-[11px] text-muted-foreground mt-0.5">{c.severity.info}</p>
                    </div>
                  </div>
                </div>
              )
            })()}

            {/* Run Analysis Card */}
            <div className="flex flex-col gap-3 px-5 py-4 rounded-lg border bg-muted/30 sm:flex-row sm:items-center sm:justify-between">
              <div className="flex items-center gap-3">
                <Play className="h-5 w-5 shrink-0 text-primary" />
                <div>
                  <p className="font-semibold text-sm">{m.complianceAnalysis}</p>
                  <p className="text-xs text-muted-foreground">{m.complianceAnalysisBody}</p>
                </div>
              </div>
              <Button
                onClick={handleStartAnalysis}
                disabled={files.length === 0 || !!runningAnalysisId}
                className="shrink-0 self-start sm:self-auto"
              >
                <Play className="mr-2 h-4 w-4" />
                {runningAnalysisId ? m.analyzing : m.runAnalysis}
              </Button>
            </div>

            {/* Progress Display */}
            {runningAnalysisId && (
              <AnalysisProgress 
                key={runningAnalysisId}
                runId={runningAnalysisId}
                onComplete={() => {
                  setAnalyzing(false)
                  setRunningAnalysisId(null)
                  fetchAnalysisRuns()
                  if (analysisRuns[0]?.id) {
                    fetchFindings(analysisRuns[0].id)
                  }
                }}
                onError={() => {
                  setAnalyzing(false)
                  setRunningAnalysisId(null)
                  fetchAnalysisRuns()
                }}
              />
            )}

            {/* Analysis Runs History */}
            {analysisRuns.length > 0 && (
              <Card className="border-2">
                <CardHeader className="pb-3">
                  <div className="flex items-center gap-2">
                    <Clock className="h-4 w-4 text-muted-foreground" />
                    <CardTitle className="text-sm font-semibold text-muted-foreground uppercase tracking-wide">{m.analysisHistory}</CardTitle>
                  </div>
                </CardHeader>
                <CardContent className="pt-6">
                  <div className="space-y-3">
                    {analysisRuns.map((run, index) => (
                      <div
                        key={run.id}
                        className="group flex flex-wrap items-center justify-between gap-x-3 gap-y-2 p-4 rounded-lg border-2 border-transparent hover:border-primary/30 hover:bg-primary/5 cursor-pointer transition-all duration-200"
                        onClick={() => {
                          router.push(`/submissions/${params.id}/analysis/${run.id}`)
                        }}
                      >
                        <div className="flex items-center gap-4 flex-1">
                          <div className="shrink-0">
                            {run.status === 'completed' ? (
                              <CheckCircle2 className="h-5 w-5 text-primary" />
                            ) : run.status === 'running' ? (
                              <Clock className="h-5 w-5 text-muted-foreground animate-spin" />
                            ) : (
                              <AlertCircle className="h-5 w-5 text-destructive" />
                            )}
                          </div>
                          <div className="flex-1">
                            <div className="flex items-center gap-3">
                              <p className="font-semibold text-base group-hover:text-primary transition-colors">
                                {m.analysisNumber(analysisRuns.length - index)}
                              </p>
                              <Badge 
                                variant={run.status === 'completed' ? 'default' : run.status === 'running' ? 'secondary' : 'destructive'}
                              >
                                {label(c.status, run.status)}
                              </Badge>
                            </div>
                            <p className="text-sm text-muted-foreground mt-1">
                              {fmt.ago(run.created_at)} · {m.findingsCount(run.findings_count || 0)}
                            </p>
                            {run.checks_completed && run.checks_completed.length > 0 && (
                              <div className="flex items-center gap-2 mt-2 flex-wrap">
                                {run.checks_completed.slice(0, 3).map((check, i) => (
                                  <Badge key={i} variant="outline" className="text-xs">
                                    {checkName(check)}
                                  </Badge>
                                ))}
                                {run.checks_completed.length > 3 && (
                                  <Badge variant="outline" className="text-xs">
                                    {m.moreChecks(run.checks_completed.length - 3)}
                                  </Badge>
                                )}
                              </div>
                            )}
                            {run.status === 'failed' && run.error_message && (
                              <p className="text-xs text-destructive mt-2 line-clamp-2" title={run.error_message}>
                                {m.runError(run.error_message)}
                              </p>
                            )}
                          </div>
                        </div>
                        <div className="flex items-center gap-2 transition-opacity focus-within:opacity-100 sm:opacity-0 sm:group-hover:opacity-100">
                          <Button
                            variant="ghost"
                            size="icon"
                            className="hover:bg-primary/20"
                          >
                            <ExternalLink className="h-4 w-4" />
                          </Button>
                          <Button
                            variant="ghost"
                            size="icon"
                            className="hover:bg-destructive/10 "
                            onClick={async (e) => {
                              e.stopPropagation()
                              if (!confirm(m.confirmDeleteRun)) return
                              try {
                                await apiClient.delete(`/analysis/runs/${run.id}`)
                                toast({
                                  title: m.toast.analysisDeletedTitle,
                                  description: m.toast.analysisDeletedBody,
                                })
                                fetchAnalysisRuns()
                              } catch (err: any) {
                                toast({
                                  title: m.toast.deleteFailedTitle,
                                  description: err.response?.data?.detail || m.toast.deleteAnalysisFailed,
                                  variant: 'destructive',
                                })
                              }
                            }}
                          >
                            <Trash2 className="h-4 w-4 text-destructive" />
                          </Button>
                        </div>
                      </div>
                    ))}
                  </div>
                </CardContent>
              </Card>
            )}

            {/* What the latest run did and did not check */}
            {!analyzing && analysisRuns[0]?.status === 'completed' && (
              <RunRecord
                inputs={analysisRuns[0].inputs}
                startedBy={analysisRuns[0].started_by}
                outdated={analysisRuns[0].outdated}
              />
            )}
            {!analyzing && analysisRuns[0]?.status === 'completed' && <RunChanges runId={analysisRuns[0].id} />}
            {!analyzing && analysisRuns[0]?.status === 'completed' && <RunRevision runId={analysisRuns[0].id} />}
            {!analyzing && analysisRuns[0]?.status === 'completed' && (
              <AnalysisCoverage coverage={analysisRuns[0].coverage} />
            )}

            {/* Where the findings are on the plan */}
            {!analyzing && findings.length > 0 && (
              <DrawingView
                submissionId={String(params.id)}
                runId={findingsRunId}
                findings={findings}
                selectedId={selectedFinding}
                focusRequest={drawingFocus}
                onPlaced={(ids) => setPlacedFindings(new Set(ids))}
                onSelect={(id) => {
                  setSelectedFinding(id)
                  document.getElementById(`finding-${id}`)?.scrollIntoView({ behavior: 'smooth', block: 'center' })
                }}
              />
            )}

            {/* Findings List */}
            {findings.length > 0 ? (
              <Card className="border-2">
                <CardHeader className="pb-3">
                  <div className="flex items-center gap-2">
                    <AlertCircle className="h-4 w-4 text-muted-foreground" />
                    <CardTitle className="text-sm font-semibold text-muted-foreground uppercase tracking-wide">{m.complianceFindings}</CardTitle>
                  </div>
                </CardHeader>
                <CardContent className="pt-0">
                  <div className="space-y-2">
                    {findings.map((finding, index) => (
                      <div
                        key={finding.id}
                        id={`finding-${finding.id}`}
                        className={`rounded-md border border-l-[6px] bg-card transition-all duration-200 ${
                          selectedFinding === finding.id ? 'ring-2 ring-primary/70 ' : ''
                        }${
                          finding.severity === 'critical' ? 'border-l-destructive' :
                          finding.severity === 'warning' ? 'border-l-chart-5' : 'border-l-info'
                        }`}
                      >
                        {/* Header row */}
                        <div className="flex flex-wrap items-center gap-x-2 gap-y-1.5 px-4 py-2.5 border-b border-inherit">
                          <span className="font-mono text-[11px] font-bold tabular-nums text-muted-foreground">{index + 1}</span>
                          <div className={`w-1.5 h-1.5 rounded-full shrink-0 ${
                            finding.severity === 'critical' ? 'bg-destructive' :
                            finding.severity === 'warning' ? 'bg-chart-5' : 'bg-info'
                          }`} />
                          <Badge
                            className={`text-[10px] px-1.5 h-4 ${
                              finding.severity === 'critical' ? 'bg-destructive text-destructive-foreground' :
                              finding.severity === 'warning' ? 'bg-chart-5 text-plate-foreground' :
                              'bg-info/15 text-info'
                            }`}
                          >
                            {label(c.severity, finding.severity)}
                          </Badge>
                          <Badge variant="outline" className="text-[10px] px-1.5 h-4">
                            {checkName(finding.category)}
                          </Badge>
                          {finding.location && (
                            <Badge variant="secondary" className="text-[10px] px-1.5 h-4">
                              {finding.location}
                            </Badge>
                          )}
                          <div className="flex-1" />
                          {placedFindings.has(finding.id) && (
                            <button
                              type="button"
                              className="flex items-center gap-1 text-[11px] font-medium text-primary underline-offset-2 hover:underline"
                              onClick={() => {
                                setSelectedFinding(finding.id)
                                setDrawingFocus((n) => n + 1)
                              }}
                            >
                              <MapPin className="h-3 w-3" />
                              {m.showOnDrawing}
                            </button>
                          )}
                          <Badge
                            variant="outline"
                            className={`text-[10px] px-1.5 h-4 ${
                              finding.status === 'resolved' ? 'border-success/40 text-success' : ''
                            }`}
                          >
                            {label(c.findingStatus, finding.status)}
                          </Badge>
                        </div>
                        {/* Body */}
                        <div className="px-4 py-3 space-y-2">
                          <p className="font-semibold text-sm">{finding.title}</p>
                          <p className="text-xs text-muted-foreground leading-relaxed">{finding.description}</p>
                          {finding.recommendation && (
                            <div className="flex items-start gap-2 pt-1">
                              <CheckCircle2 className="h-3.5 w-3.5 text-primary mt-0.5 shrink-0" />
                              <p className="text-xs text-foreground/80">{finding.recommendation}</p>
                            </div>
                          )}
                          <FindingRule metadata={finding.metadata} />
                          <FindingEvidence metadata={finding.metadata} />
                        </div>
                      </div>
                    ))}
                  </div>
                </CardContent>
              </Card>
            ) : analysisRuns.length === 0 ? (
              <Card className="brick-flat border-transparent bg-transparent">
                <CardContent className="pt-6">
                  <div className="well p-12">
                    <EmptyScene />
                    <Play className="h-8 w-8 text-muted-foreground mx-auto mb-3" />
                    <h3 className="text-sm font-semibold mb-1">{m.readyTitle}</h3>
                    <p className="text-muted-foreground mb-4 text-sm max-w-md mx-auto">
                      {m.readyBody}
                    </p>
                    {files.length === 0 && (
                      <input
                        type="file"
                        id="file-upload-analysis"
                        multiple
                        accept=".dwg,.dxf,.ifc,.pdf"
                        onChange={handleFileUpload}
                        className="hidden"
                      />
                    )}
                    {files.length === 0 ? (
                      <Button asChild disabled={uploading} size="lg">
                        <label htmlFor="file-upload-analysis" className="cursor-pointer">
                          <Upload className="mr-2 h-5 w-5" />
                          {m.uploadToStart}
                        </label>
                      </Button>
                    ) : (
                      <Button onClick={handleStartAnalysis} size="lg">
                        <Play className="mr-2 h-5 w-5" />
                        {m.runFirstAnalysis}
                      </Button>
                    )}
                  </div>
                </CardContent>
              </Card>
            ) : null}
          </TabsContent>

          <TabsContent value="history" className="space-y-4">
            <SubmissionHistory submissionId={String(params.id)} />
          </TabsContent>

          <TabsContent value="settings" className="space-y-4">
            <Card className="border-2">
              <CardHeader className="border-b">
                <CardTitle>{m.editTitle}</CardTitle>
                <CardDescription>{m.editDescription}</CardDescription>
              </CardHeader>
              <CardContent className="pt-6">
                <form onSubmit={handleUpdateSubmission} className="space-y-4 max-w-lg">
                  <div className="space-y-2">
                    <Label htmlFor="edit-name">{m.name}</Label>
                    <Input
                      id="edit-name"
                      value={editForm.name}
                      onChange={(e) => setEditForm(f => ({ ...f, name: e.target.value }))}
                      required
                    />
                  </div>
                  <div className="space-y-2">
                    <Label htmlFor="edit-description">{m.description}</Label>
                    <Textarea
                      id="edit-description"
                      value={editForm.description}
                      onChange={(e) => setEditForm(f => ({ ...f, description: e.target.value }))}
                      rows={3}
                      placeholder={m.descriptionPlaceholder}
                    />
                  </div>
                  <Button type="submit" disabled={saving}>
                    {saving ? m.saving : m.saveChanges}
                  </Button>
                </form>
              </CardContent>
            </Card>

            <Card className="border-destructive/30">
              <CardHeader>
                <CardTitle className="text-destructive">{m.dangerZone}</CardTitle>
                <CardDescription>{m.dangerBody}</CardDescription>
              </CardHeader>
              <CardContent>
                <Button variant="destructive" onClick={() => setShowDeleteSubmissionDialog(true)}>
                  <Trash2 className="mr-2 h-4 w-4" />
                  {m.deleteSubmission}
                </Button>
              </CardContent>
            </Card>
          </TabsContent>
        </Tabs>
      </div>

      {/* Delete Submission Confirmation Dialog */}
      <AlertDialog open={showDeleteSubmissionDialog} onOpenChange={setShowDeleteSubmissionDialog}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>{m.deleteSubmission}</AlertDialogTitle>
            <AlertDialogDescription>
              {m.deleteSubmissionConfirm.before}<strong>{submission?.name}</strong>{m.deleteSubmissionConfirm.after}
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel>{c.actions.cancel}</AlertDialogCancel>
            <AlertDialogAction
              className="bg-destructive text-destructive-foreground hover:bg-destructive/90"
              onClick={handleDelete}
            >
              {m.deleteSubmission}
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>

      {/* Delete File Confirmation Dialog */}
      <AlertDialog open={deleteDialogOpen} onOpenChange={setDeleteDialogOpen}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>{m.deleteFileTitle}</AlertDialogTitle>
            <AlertDialogDescription>
              {m.deleteFileConfirm.before}<strong>{fileToDelete?.filename}</strong>{m.deleteFileConfirm.after}
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel onClick={() => { setDeleteDialogOpen(false); setFileToDelete(null) }}>
              {c.actions.cancel}
            </AlertDialogCancel>
            <AlertDialogAction
              className="bg-destructive text-destructive-foreground hover:bg-destructive/90"
              onClick={() => {
                if (fileToDelete) {
                  handleDeleteFile(fileToDelete.id, fileToDelete.filename)
                }
              }}
            >
              {c.actions.delete}
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
      <PdfViewer document={viewing} onClose={() => setViewing(null)} />
    </>
  )
}
