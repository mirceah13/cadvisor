'use client'

import { useState } from 'react'
import { useLoadingRouter } from '@/hooks/use-loading-router'
import { DashboardNav } from '@/components/dashboard-nav'
import { Button } from '@/components/ui/button'
import { Card } from '@/components/ui/card'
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
import { useAuth } from '@/hooks/use-auth'
import { apiClient } from '@/lib/api-client'
import { ArrowLeft, Upload, FileText, Loader2 } from 'lucide-react'
import Link from 'next/link'
import { LoadingLink } from '@/components/loading-link'
import { PageHeader } from '@/components/page-header'
import { useFormat, useMessages } from '@/lib/i18n'
import { common } from '@/lib/i18n/common'
import { messages } from './messages'

export default function UploadKnowledgePage() {
  const router = useLoadingRouter()
  const { accessToken } = useAuth()
  const m = useMessages(messages)
  const c = useMessages(common)
  const fmt = useFormat()
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [uploadProgress, setUploadProgress] = useState(0)
  const [selectedFile, setSelectedFile] = useState<File | null>(null)
  const [formData, setFormData] = useState({
    title: '',
    description: '',
    category: 'building_code',
    sourceType: 'document',
  })

  const handleFileSelect = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0]
    if (file) {
      setSelectedFile(file)
      if (!formData.title) {
        // Auto-fill title from filename
        setFormData({ ...formData, title: file.name.replace(/\.[^/.]+$/, '') })
      }
    }
  }

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    setLoading(true)
    setError('')
    setUploadProgress(0)

    try {
      let fileId: string | null = null

      // Step 1: Upload file if document type
      if (formData.sourceType === 'document' && selectedFile) {
        console.log('Step 1: Uploading file via API...')
        
        // Create form data for file upload
        const uploadFormData = new FormData()
        uploadFormData.append('file', selectedFile)
        
        // Upload directly through API
        const uploadResponse: any = await apiClient.post(
          '/files/upload',
          uploadFormData,
          {
            headers: { 
              Authorization: `Bearer ${accessToken}`,
              'Content-Type': 'multipart/form-data'
            },
          }
        )

        fileId = uploadResponse.data?.id || uploadResponse.id
        console.log('File uploaded successfully, file ID:', fileId)
        setUploadProgress(70)
      }

      // Step 2: Create knowledge source
      console.log('Step 2: Creating knowledge source...')
      const sourceData: any = {
        title: formData.title,
        source_type: formData.sourceType,
        category: formData.category,
        metadata: {
          description: formData.description,
        },
      }

      if (formData.sourceType === 'document' && fileId) {
        sourceData.file_id = fileId
      }

      const response: any = await apiClient.post('/kb/sources', sourceData, {
        headers: { Authorization: `Bearer ${accessToken}` },
      })

      setUploadProgress(100)

      const source = response.data || response
      console.log('Knowledge source created:', source.id)

      // Navigate to knowledge base list
      setTimeout(() => {
        router.push('/knowledge-base')
      }, 500)
    } catch (err: any) {
      console.error('Upload failed:', err)
      console.error('Error details:', {
        message: err.message,
        response: err.response,
        code: err.code,
      })

      let errorMessage = m.uploadFailed

      if (err.response?.data?.detail) {
        errorMessage =
          typeof err.response.data.detail === 'string'
            ? err.response.data.detail
            : m.serverError
      } else if (!err.response) {
        errorMessage = m.networkError
      }

      setError(errorMessage)
      setUploadProgress(0)
    } finally {
      setLoading(false)
    }
  }

  return (
    <>
      <DashboardNav />
      <div className="assemble flex-1 space-y-6 px-4 pb-14 pt-7 sm:px-8 container max-w-2xl">
        <PageHeader
          title={m.title}
          description={m.description}
        />

        {error && (
          <p className="text-sm text-destructive">{error}</p>
        )}

        {uploadProgress > 0 && uploadProgress < 100 && (
          <Card className="p-6">
            <div className="space-y-2">
              <div className="flex items-center justify-between text-sm">
                <span className="font-medium">{m.uploading}</span>
                <span className="text-muted-foreground">{uploadProgress}%</span>
              </div>
              <div className="w-full bg-muted rounded-[3px] h-2 ">
                <div
                  className="brick-seams bg-plate h-2 rounded-[1px] transition-all duration-300"
                  style={{ width: `${uploadProgress}%` }}
                ></div>
              </div>
            </div>
          </Card>
        )}

        <Card className="p-6">
          <form onSubmit={handleSubmit} className="space-y-6">
            <div className="space-y-2">
              <Label htmlFor="title">{m.documentTitle}</Label>
              <Input
                id="title"
                placeholder={m.documentTitlePlaceholder}
                value={formData.title}
                onChange={(e) => setFormData({ ...formData, title: e.target.value })}
                required
              />
            </div>

            <div className="space-y-2">
              <Label htmlFor="description">{m.descriptionLabel}</Label>
              <Textarea
                id="description"
                placeholder={m.descriptionPlaceholder}
                rows={3}
                value={formData.description}
                onChange={(e) => setFormData({ ...formData, description: e.target.value })}
              />
            </div>

            <div className="space-y-2">
              <Label htmlFor="category">{m.category}</Label>
              <Select
                value={formData.category}
                onValueChange={(value) => setFormData({ ...formData, category: value })}
              >
                <SelectTrigger id="category">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="building_code">{m.categories.building_code}</SelectItem>
                  <SelectItem value="fire_safety">{m.categories.fire_safety}</SelectItem>
                  <SelectItem value="accessibility">{m.categories.accessibility}</SelectItem>
                  <SelectItem value="structural">{m.categories.structural}</SelectItem>
                  <SelectItem value="mechanical">{m.categories.mechanical}</SelectItem>
                  <SelectItem value="electrical">{m.categories.electrical}</SelectItem>
                  <SelectItem value="plumbing">{m.categories.plumbing}</SelectItem>
                  <SelectItem value="environmental">{m.categories.environmental}</SelectItem>
                  <SelectItem value="other">{m.categories.other}</SelectItem>
                </SelectContent>
              </Select>
              <p className="text-xs text-muted-foreground">
                {m.categoryHint}
              </p>
            </div>

            <div className="space-y-2">
              <Label htmlFor="file">{m.file}</Label>
              <div className="well border-2 p-8 transition-colors hover:border-plate">
                <input
                  type="file"
                  id="file"
                  className="hidden"
                  accept=".pdf,.doc,.docx,.txt"
                  onChange={handleFileSelect}
                  required
                />
                <label
                  htmlFor="file"
                  className="cursor-pointer flex flex-col items-center justify-center"
                >
                  {selectedFile ? (
                    <>
                      <FileText className="h-12 w-12 text-primary mb-4" />
                      <p className="text-sm font-medium">{selectedFile.name}</p>
                      <p className="text-xs text-muted-foreground mt-1">
                        {fmt.bytes(selectedFile.size)}
                      </p>
                      <Button type="button" variant="ghost" size="sm" className="mt-4">
                        {m.changeFile}
                      </Button>
                    </>
                  ) : (
                    <>
                      <Upload className="h-12 w-12 text-muted-foreground mb-4" />
                      <p className="text-sm font-medium mb-2">{m.clickOrDrag}</p>
                      <p className="text-xs text-muted-foreground">
                        {m.formats}
                      </p>
                    </>
                  )}
                </label>
              </div>
              <p className="text-xs text-muted-foreground">
                {m.fileHint}
              </p>
            </div>

            <div className="flex gap-4">
              <Button type="submit" disabled={loading || !selectedFile}>
                {loading ? (
                  <>
                    <Loader2 className="mr-2 h-4 w-4 animate-spin" />
                    {m.uploading}
                  </>
                ) : (
                  <>
                    <Upload className="mr-2 h-4 w-4" />
                    {m.submit}
                  </>
                )}
              </Button>
              <Button type="button" variant="outline" asChild>
                <LoadingLink href="/knowledge-base">{c.actions.cancel}</LoadingLink>
              </Button>
            </div>
          </form>
        </Card>

        <div className="rounded-md border border-border p-4">
          <p className="text-xs font-medium text-muted-foreground mb-2">{m.howItWorks}</p>
          <ul className="text-xs text-muted-foreground space-y-1 list-disc pl-4">
            {m.steps.map((step) => (
              <li key={step}>{step}</li>
            ))}
          </ul>
        </div>
      </div>
    </>
  )
}

