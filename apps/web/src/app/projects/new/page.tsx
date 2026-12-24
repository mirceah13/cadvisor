'use client'

import { useState } from 'react'
import { useLoadingRouter } from '@/hooks/use-loading-router'
import { DashboardNav } from '@/components/dashboard-nav'
import { PageHeader } from '@/components/page-header'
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
import { projectsApi } from '@/lib/api-client'
import { ArrowLeft } from 'lucide-react'
import Link from 'next/link'
import { LoadingLink } from '@/components/loading-link'
import { useMessages } from '@/lib/i18n'
import { common } from '@/lib/i18n/common'
import { messages as projectMessages } from '../messages'
import { messages } from './messages'

export default function NewProjectPage() {
  const router = useLoadingRouter()
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const m = useMessages(messages)
  const c = useMessages(common)
  const types = useMessages(projectMessages).types
  const [formData, setFormData] = useState({
    name: '',
    description: '',
    type: 'building',
  })

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    setLoading(true)
    setError('')

    try {
      const project = await projectsApi.create(formData)
      if (project?.id) {
        router.push(`/projects/${project.id}`)
      } else {
        throw new Error('Invalid response from server')
      }
    } catch (err: any) {
      console.error('Failed to create project:', err)
      
      let errorMessage = m.errorGeneric
      
      if (err.code === 'ECONNABORTED') {
        errorMessage = m.errorTimeout
      } else if (err.response?.data?.detail) {
        errorMessage = typeof err.response.data.detail === 'string' 
          ? err.response.data.detail 
          : m.errorServerRetry
      } else if (err.response?.status === 403) {
        errorMessage = m.errorForbidden
      } else if (err.response?.status === 500) {
        errorMessage = m.errorServer
      } else if (!err.response) {
        errorMessage = m.errorNetwork
      }
      
      setError(errorMessage)
    } finally {
      setLoading(false)
    }
  }

  return (
    <>
      <DashboardNav />
      <div className="assemble flex-1 px-4 pb-14 pt-7 sm:px-8 container max-w-2xl">
        <PageHeader
          title={m.title}
          description={m.description}
          className="mb-8"
        />

        {error && (
          <p className="text-sm text-destructive mb-4">{error}</p>
        )}

        <Card className="p-6">
          <form onSubmit={handleSubmit} className="space-y-6">
            <div className="space-y-2">
              <Label htmlFor="name">{m.nameLabel}</Label>
              <Input
                id="name"
                placeholder={m.namePlaceholder}
                value={formData.name}
                onChange={(e) => setFormData({ ...formData, name: e.target.value })}
                required
              />
            </div>

            <div className="space-y-2">
              <Label htmlFor="description">{m.descriptionLabel}</Label>
              <Textarea
                id="description"
                placeholder={m.descriptionPlaceholder}
                rows={4}
                value={formData.description}
                onChange={(e) =>
                  setFormData({ ...formData, description: e.target.value })
                }
              />
            </div>

            <div className="space-y-2">
              <Label htmlFor="type">{m.typeLabel}</Label>
              <Select
                value={formData.type}
                onValueChange={(value) => setFormData({ ...formData, type: value })}
              >
                <SelectTrigger id="type">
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

            <div className="flex gap-4">
              <Button type="submit" disabled={loading}>
                {loading ? m.creating : m.create}
              </Button>
              <Button type="button" variant="outline" asChild>
                <LoadingLink href="/projects">{c.actions.cancel}</LoadingLink>
              </Button>
            </div>
          </form>
        </Card>
      </div>
    </>
  )
}

