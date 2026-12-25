'use client'

import { useState } from 'react'
import { useLoadingRouter } from '@/hooks/use-loading-router'
import Link from 'next/link'
import { LoadingLink } from '@/components/loading-link'
import axios from 'axios'
import { Button } from '@/components/ui/button'
import { AuthShell } from '@/components/auth-shell'
import { useLang, useMessages } from '@/lib/i18n'
import { messages } from '../messages'

const API_URL = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000'

export default function SignupPage() {
  const router = useLoadingRouter()
  const all = useMessages(messages)
  const m = all.signup
  const s = all.shared
  const { lang } = useLang()
  const [formData, setFormData] = useState({
    email: '',
    password: '',
    confirmPassword: '',
    fullName: '',
    organizationName: '',
    acceptTerms: false
  })
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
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

    if (password.length < 8) feedback.push(s.strength.length)
    if (!/[A-Z]/.test(password)) feedback.push(s.strength.upper)
    if (!/[a-z]/.test(password)) feedback.push(s.strength.lower)
    if (!/\d/.test(password)) feedback.push(s.strength.number)
    if (!/[^A-Za-z0-9]/.test(password)) feedback.push(s.strength.special)

    return {
      score,
      feedback: feedback.length ? s.strength.add(feedback) : s.strength.strong
    }
  }

  const handlePasswordChange = (password: string) => {
    setFormData({ ...formData, password })
    setPasswordStrength(validatePassword(password))
  }

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    setLoading(true)
    setError('')

    // Validation
    if (formData.password !== formData.confirmPassword) {
      setError(s.passwordsDoNotMatch)
      setLoading(false)
      return
    }

    if (passwordStrength.score < 3) {
      setError(s.chooseStronger)
      setLoading(false)
      return
    }

    if (!formData.acceptTerms) {
      setError(m.acceptTermsError)
      setLoading(false)
      return
    }

    try {
      // Create organization and user
      const response = await axios.post(`${API_URL}/api/v1/auth/register`, {
        email: formData.email,
        password: formData.password,
        full_name: formData.fullName,
        organization_name: formData.organizationName,
        language: lang,
        accept_terms: formData.acceptTerms
      })

      if (response.data) {
        // Redirect to login with success message
        router.push('/auth/login?registered=true')
      }
    } catch (error: any) {
      console.error('Registration error:', error.response?.data || error.message)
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
    <AuthShell>
        <div>
          <h2 className="text-center font-display text-3xl font-bold tracking-tight text-foreground">
            {m.title}
          </h2>
          <p className="mt-2 text-center text-sm text-muted-foreground">
            {m.haveAccount}{' '}
            <LoadingLink href="/auth/login" className="font-semibold text-primary-deep underline-offset-4 hover:underline dark:text-primary">
              {m.signIn}
            </LoadingLink>
          </p>
        </div>

        {error && (
          <div className="notice border-destructive/40 bg-destructive/10">
            <p className="text-sm text-destructive">{error}</p>
          </div>
        )}

        <form className="mt-8 space-y-6" onSubmit={handleSubmit}>
          <div className="space-y-4">
            <div>
              <label htmlFor="fullName" className="block text-sm font-medium text-foreground">
                {m.fullName}
              </label>
              <input
                id="fullName"
                name="fullName"
                type="text"
                required
                value={formData.fullName}
                onChange={(e) => setFormData({ ...formData, fullName: e.target.value })}
                className="mt-1 field"
                placeholder={m.fullNamePlaceholder}
              />
            </div>

            <div>
              <label htmlFor="email" className="block text-sm font-medium text-foreground">
                {s.email}
              </label>
              <input
                id="email"
                name="email"
                type="email"
                autoComplete="email"
                required
                value={formData.email}
                onChange={(e) => setFormData({ ...formData, email: e.target.value })}
                className="mt-1 field"
                placeholder={s.emailPlaceholder}
              />
            </div>

            <div>
              <label htmlFor="organizationName" className="block text-sm font-medium text-foreground">
                {m.organizationName}
              </label>
              <input
                id="organizationName"
                name="organizationName"
                type="text"
                required
                value={formData.organizationName}
                onChange={(e) => setFormData({ ...formData, organizationName: e.target.value })}
                className="mt-1 field"
                placeholder={m.organizationPlaceholder}
              />
            </div>

            <div>
              <label htmlFor="password" className="block text-sm font-medium text-foreground">
                {s.password}
              </label>
              <input
                id="password"
                name="password"
                type="password"
                autoComplete="new-password"
                required
                value={formData.password}
                onChange={(e) => handlePasswordChange(e.target.value)}
                className="mt-1 field"
                placeholder="••••••••"
              />
              {formData.password && (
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
                  <p className="mt-1 text-xs text-muted-foreground">{validatePassword(formData.password).feedback}</p>
                </div>
              )}
            </div>

            <div>
              <label htmlFor="confirmPassword" className="block text-sm font-medium text-foreground">
                {m.confirmPassword}
              </label>
              <input
                id="confirmPassword"
                name="confirmPassword"
                type="password"
                autoComplete="new-password"
                required
                value={formData.confirmPassword}
                onChange={(e) => setFormData({ ...formData, confirmPassword: e.target.value })}
                className="mt-1 field"
                placeholder="••••••••"
              />
              {formData.confirmPassword && formData.password !== formData.confirmPassword && (
                <p className="mt-1 text-xs text-destructive">{s.passwordsDoNotMatch}</p>
              )}
            </div>

            <div className="flex items-start">
              <input
                id="acceptTerms"
                name="acceptTerms"
                type="checkbox"
                checked={formData.acceptTerms}
                onChange={(e) => setFormData({ ...formData, acceptTerms: e.target.checked })}
                className="mt-1 h-4 w-4 rounded-[3px] border-input"
              />
              <label htmlFor="acceptTerms" className="ml-2 block text-sm text-foreground">
                {m.agree(
                  (text) => (
                    <LoadingLink key="terms" href="/terms" className="text-primary hover:text-primary/80 transition-colors">
                      {text}
                    </LoadingLink>
                  ),
                  (text) => (
                    <LoadingLink key="privacy" href="/privacy" className="text-primary hover:text-primary/80 transition-colors">
                      {text}
                    </LoadingLink>
                  )
                )}
              </label>
            </div>
          </div>

          <Button
            type="submit"
            className="w-full"
            disabled={loading}
          >
            {loading ? m.creating : m.create}
          </Button>
        </form>

        <div className="mt-6">
          <div className="relative">
            <div className="absolute inset-0 flex items-center">
              <div className="w-full border-t border-border" />
            </div>
            <div className="relative flex justify-center text-sm">
              <span className="bg-card px-2 text-muted-foreground">{m.orSignUpWith}</span>
            </div>
          </div>

          <div className="mt-6">
            <p className="text-center text-sm text-muted-foreground">
              {m.useSignInPage((text) => (
                <LoadingLink key="login" href="/auth/login" className="font-semibold text-primary-deep underline-offset-4 hover:underline dark:text-primary">{text}</LoadingLink>
              ))}
            </p>
          </div>
        </div>
      </AuthShell>
  )
}

