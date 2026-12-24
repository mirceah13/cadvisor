'use client'

import { useState } from 'react'
import { useLoadingRouter } from '@/hooks/use-loading-router'
import { useAuth } from '@/hooks/use-auth'
import { Card } from '@/components/ui/card'
import { Button } from '@/components/ui/button'
import { api } from '@/lib/api-client'
import { DashboardNav } from '@/components/dashboard-nav'
import { PageHeader } from '@/components/page-header'
import { useMessages } from '@/lib/i18n'
import { common } from '@/lib/i18n/common'
import { messages } from './messages'

export default function SecurityPage() {
  const router = useLoadingRouter()
  const { user } = useAuth()
  const m = useMessages(messages)
  const c = useMessages(common)
  const [formData, setFormData] = useState({
    currentPassword: '',
    newPassword: '',
    confirmPassword: ''
  })
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [success, setSuccess] = useState(false)
  const [passwordStrength, setPasswordStrength] = useState({
    score: 0,
    feedback: ''
  })

  const validatePassword = (password: string) => {
    let score = 0
    let feedback = []

    if (password.length >= 8) score++
    if (password.length >= 12) score++
    if (/[a-z]/.test(password) && /[A-Z]/.test(password)) score++
    if (/\d/.test(password)) score++
    if (/[^A-Za-z0-9]/.test(password)) score++

    if (password.length < 8) feedback.push(m.strength.length)
    if (!/[A-Z]/.test(password)) feedback.push(m.strength.upper)
    if (!/[a-z]/.test(password)) feedback.push(m.strength.lower)
    if (!/\d/.test(password)) feedback.push(m.strength.number)
    if (!/[^A-Za-z0-9]/.test(password)) feedback.push(m.strength.special)

    return {
      score,
      feedback: feedback.length ? m.strength.add(feedback) : m.strength.strong
    }
  }

  const handlePasswordChange = (password: string) => {
    setFormData({ ...formData, newPassword: password })
    setPasswordStrength(validatePassword(password))
  }

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    setLoading(true)
    setError('')
    setSuccess(false)

    // Validation
    if (formData.newPassword !== formData.confirmPassword) {
      setError(m.newPasswordsDoNotMatch)
      setLoading(false)
      return
    }

    if (passwordStrength.score < 3) {
      setError(m.chooseStronger)
      setLoading(false)
      return
    }

    try {
      await api.post('/api/v1/auth/change-password', {
        current_password: formData.currentPassword,
        new_password: formData.newPassword
      })

      setSuccess(true)
      setFormData({
        currentPassword: '',
        newPassword: '',
        confirmPassword: ''
      })

      // Redirect after success
      setTimeout(() => {
        router.push('/profile')
      }, 2000)
    } catch (error: any) {
      console.error('Password change error:', error)
      setError(error.response?.data?.detail || m.failed)
    } finally {
      setLoading(false)
    }
  }

  const getPasswordStrengthColor = () => {
    if (passwordStrength.score < 2) return 'bg-destructive'
    if (passwordStrength.score < 4) return 'bg-chart-5'
    return 'bg-success'
  }

  return (
    <>
      <DashboardNav />
      <div className="assemble flex-1 space-y-6 px-4 pb-14 pt-7 sm:px-8 container max-w-2xl">
        <PageHeader
          title={m.title}
          description={m.description}
        />

        <Card className="p-6">
          <h2 className="text-base font-semibold mb-6">{m.changePassword}</h2>

          {success && (
            <p className="mb-4 text-sm text-success">
              {m.changed}
            </p>
          )}

          {error && (
            <p className="mb-4 text-sm text-destructive">{error}</p>
          )}

          <form onSubmit={handleSubmit} className="space-y-4">
            <div>
              <label htmlFor="currentPassword" className="block text-sm font-medium text-muted-foreground mb-1">
                {m.currentPassword}
              </label>
              <input
                id="currentPassword"
                type="password"
                required
                value={formData.currentPassword}
                onChange={(e) => setFormData({ ...formData, currentPassword: e.target.value })}
                className="field"
              />
            </div>

            <div>
              <label htmlFor="newPassword" className="block text-sm font-medium text-muted-foreground mb-1">
                {m.newPassword}
              </label>
              <input
                id="newPassword"
                type="password"
                required
                value={formData.newPassword}
                onChange={(e) => handlePasswordChange(e.target.value)}
                className="field"
              />
              {formData.newPassword && (
                <div className="mt-2">
                  <div className="flex gap-1">
                    {[...Array(5)].map((_, i) => (
                      <div
                        key={i}
                        className={`h-1 flex-1 rounded ${
                          i < passwordStrength.score ? getPasswordStrengthColor() : 'bg-muted'
                        }`}
                      />
                    ))}
                  </div>
                  <p className="mt-1 text-xs text-muted-foreground">{validatePassword(formData.newPassword).feedback}</p>
                </div>
              )}
            </div>

            <div>
              <label htmlFor="confirmPassword" className="block text-sm font-medium text-muted-foreground mb-1">
                {m.confirmNewPassword}
              </label>
              <input
                id="confirmPassword"
                type="password"
                required
                value={formData.confirmPassword}
                onChange={(e) => setFormData({ ...formData, confirmPassword: e.target.value })}
                className="field"
              />
              {formData.confirmPassword && formData.newPassword !== formData.confirmPassword && (
                <p className="mt-1 text-xs text-destructive">{m.passwordsDoNotMatch}</p>
              )}
            </div>

            <div className="flex gap-3 pt-4">
              <Button
                type="submit"
                disabled={loading}
              >
                {loading ? m.changing : m.changePassword}
              </Button>
              <Button
                type="button"
                variant="outline"
                onClick={() => router.back()}
              >
                {c.actions.cancel}
              </Button>
            </div>
          </form>

          <div className="mt-8 border-t pt-6">
            <h3 className="text-sm font-semibold mb-2">{m.requirements}</h3>
            <ul className="space-y-1 text-sm text-muted-foreground">
              <li>• {m.requirementLength}</li>
              <li>• {m.requirementCase}</li>
              <li>• {m.requirementNumber}</li>
              <li>• {m.requirementSpecial}</li>
            </ul>
          </div>
        </Card>
      </div>
    </>
  )
}
