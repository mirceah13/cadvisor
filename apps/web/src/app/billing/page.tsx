'use client'

import { useEffect, useState } from 'react'
import { DashboardNav } from '@/components/dashboard-nav'
import { Button } from '@/components/ui/button'
import { Card } from '@/components/ui/card'
import { Badge } from '@/components/ui/badge'
import { useAuth } from '@/hooks/use-auth'
import { apiClient } from '@/lib/api-client'
import { CreditCard, Calendar, TrendingUp, CheckCircle2 } from 'lucide-react'
import { PageHeader } from '@/components/page-header'
import { useFormat, useMessages } from '@/lib/i18n'
import { common } from '@/lib/i18n/common'
import { messages } from './messages'

interface Subscription {
  id: string
  plan: string
  status: string
  trial_ends_at: string | null
  current_period_start: string
  current_period_end: string
  limits: {
    projects: number
    submissions_per_month: number
    storage_gb: number
  }
}

interface Usage {
  projects_used: number
  submissions_this_month: number
  storage_used_gb: number
}

export default function BillingPage() {
  const { accessToken } = useAuth()
  const [subscription, setSubscription] = useState<Subscription | null>(null)
  const [usage, setUsage] = useState<Usage | null>(null)
  const [loading, setLoading] = useState(true)
  const [upgrading, setUpgrading] = useState(false)
  const [upgradeError, setUpgradeError] = useState('')
  const m = useMessages(messages)
  const c = useMessages(common)
  const fmt = useFormat()

  // Plans in upgrade order; the API refuses downgrades
  const nextPlan: Record<string, { id: string; name: string }> = {
    trial: { id: 'pro', name: 'Professional' },
    pro: { id: 'enterprise', name: 'Enterprise' },
  }
  const upgradeTarget = subscription ? nextPlan[subscription.plan] : undefined
  const trialExpired =
    subscription?.status === 'trial' &&
    !!subscription.trial_ends_at &&
    new Date(subscription.trial_ends_at) < new Date()

  const upgrade = async () => {
    if (!upgradeTarget) return
    setUpgrading(true)
    setUpgradeError('')
    try {
      const res = await apiClient.post<{ subscription: Subscription }>('/billing/upgrade', {
        tier: upgradeTarget.id,
      })
      setSubscription(res.subscription)
    } catch (err: any) {
      const detail = err?.response?.data?.detail
      setUpgradeError(typeof detail === 'string' ? detail : m.changeFailed)
    } finally {
      setUpgrading(false)
    }
  }

  useEffect(() => {
    const fetchBillingInfo = async () => {
      if (!accessToken) return

      try {
        const [subRes, usageRes] = await Promise.all([
          apiClient.get<Subscription>('/billing/subscription', {
            headers: { Authorization: `Bearer ${accessToken}` },
          }),
          apiClient.get<Usage>('/billing/usage', {
            headers: { Authorization: `Bearer ${accessToken}` },
          }),
        ])
        // apiClient.get already returns the response body
        setSubscription(subRes)
        setUsage(usageRes)
      } catch (error) {
        console.error('Failed to fetch billing info:', error)
      } finally {
        setLoading(false)
      }
    }

    fetchBillingInfo()
  }, [accessToken])

  const getUsagePercentage = (used: number, limit: number) => {
    return Math.min((used / limit) * 100, 100)
  }

  const getUsageColor = (percentage: number) => {
    if (percentage >= 90) return 'bg-destructive'
    if (percentage >= 70) return 'bg-chart-5'
    return 'bg-plate'
  }

  if (loading) {
    return (
      <>
        <DashboardNav />
        <div className="assemble flex-1 px-4 pb-14 pt-7 sm:px-8 container">
          <div className="animate-pulse space-y-4">
            <div className="h-8 bg-muted rounded w-1/3"></div>
            <div className="h-32 bg-muted rounded"></div>
          </div>
        </div>
      </>
    )
  }

  return (
    <>
      <DashboardNav />
      <div className="assemble flex-1 space-y-6 px-4 pb-14 pt-7 sm:px-8 container max-w-4xl">
        <PageHeader
          title={m.title}
          description={m.description}
        />

        {/* Current Plan */}
        <Card className="p-6">
          <div className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
            <div>
              <div className="flex items-center gap-3 mb-2">
                <h3 className="text-xl font-semibold">{m.currentPlan}</h3>
                <Badge variant="secondary">
                  {subscription?.plan
                    ? m.plans[subscription.plan] ?? subscription.plan.charAt(0).toUpperCase() + subscription.plan.slice(1)
                    : m.plans.trial}
                </Badge>
                {subscription?.status === 'active' && (
                  <Badge variant="outline" className="gap-1">
                    <CheckCircle2 className="h-3 w-3" />
                    {c.status.active}
                  </Badge>
                )}
              </div>
              {subscription?.trial_ends_at && (
                <p className="text-sm text-muted-foreground">
                  {trialExpired ? m.trialEnded(fmt.date(subscription.trial_ends_at)) : m.trialEnds(fmt.date(subscription.trial_ends_at))}
                </p>
              )}
              {trialExpired && (
                <p className="text-sm text-destructive mt-1">
                  {m.trialOver}
                </p>
              )}
              {upgradeError && <p className="text-sm text-destructive mt-1">{upgradeError}</p>}
              {subscription?.current_period_end && (
                <p className="text-sm text-muted-foreground">
                  <Calendar className="inline h-3 w-3 mr-1" />
                  {m.renews(fmt.date(subscription.current_period_end))}
                </p>
              )}
            </div>
            <div className="flex gap-2">
              {upgradeTarget && (
                <Button onClick={upgrade} disabled={upgrading}>
                  <CreditCard className="mr-2 h-4 w-4" />
                  {upgrading ? m.upgrading : m.upgradeTo(upgradeTarget.name)}
                </Button>
              )}
            </div>
          </div>
        </Card>

        {/* Usage */}
        <div className="space-y-4">
          <h3 className="text-sm font-semibold">{m.usage}</h3>
          
          <Card className="p-6">
            <div className="space-y-6">
              {/* Projects */}
              <div>
                <div className="flex items-center justify-between mb-2">
                  <span className="text-sm font-medium">{c.nav.projects}</span>
                  <span className="text-sm text-muted-foreground">
                    {usage?.projects_used || 0} / {subscription?.limits?.projects || 0}
                  </span>
                </div>
                <div className="h-3 w-full overflow-hidden rounded-[3px] border border-input bg-muted shadow-[inset_0_2px_0_0_hsl(var(--stud-shade))]">
                  <div
                    className={`brick-seams h-full rounded-[1px] transition-all ${getUsageColor(
                      getUsagePercentage(
                        usage?.projects_used || 0,
                        subscription?.limits?.projects || 1
                      )
                    )}`}
                    style={{
                      width: `${getUsagePercentage(
                        usage?.projects_used || 0,
                        subscription?.limits?.projects || 1
                      )}%`,
                    }}
                  />
                </div>
              </div>

              {/* Submissions */}
              <div>
                <div className="flex items-center justify-between mb-2">
                  <span className="text-sm font-medium">{c.nav.submissions}</span>
                  <span className="text-sm text-muted-foreground">
                    {usage?.submissions_this_month || 0} /{' '}
                    {subscription?.limits?.submissions_per_month || 0}
                  </span>
                </div>
                <div className="h-3 w-full overflow-hidden rounded-[3px] border border-input bg-muted shadow-[inset_0_2px_0_0_hsl(var(--stud-shade))]">
                  <div
                    className={`brick-seams h-full rounded-[1px] transition-all ${getUsageColor(
                      getUsagePercentage(
                        usage?.submissions_this_month || 0,
                        subscription?.limits?.submissions_per_month || 1
                      )
                    )}`}
                    style={{
                      width: `${getUsagePercentage(
                        usage?.submissions_this_month || 0,
                        subscription?.limits?.submissions_per_month || 1
                      )}%`,
                    }}
                  />
                </div>
              </div>

              {/* Storage */}
              <div>
                <div className="flex items-center justify-between mb-2">
                  <span className="text-sm font-medium">{m.storage}</span>
                  <span className="text-sm text-muted-foreground">
                    {usage?.storage_used_gb != null
                      ? fmt.number(usage.storage_used_gb, { minimumFractionDigits: 2, maximumFractionDigits: 2 })
                      : 0}{' '}
                    GB /{' '}
                    {subscription?.limits?.storage_gb || 0} GB
                  </span>
                </div>
                <div className="h-3 w-full overflow-hidden rounded-[3px] border border-input bg-muted shadow-[inset_0_2px_0_0_hsl(var(--stud-shade))]">
                  <div
                    className={`brick-seams h-full rounded-[1px] transition-all ${getUsageColor(
                      getUsagePercentage(
                        usage?.storage_used_gb || 0,
                        subscription?.limits?.storage_gb || 1
                      )
                    )}`}
                    style={{
                      width: `${getUsagePercentage(
                        usage?.storage_used_gb || 0,
                        subscription?.limits?.storage_gb || 1
                      )}%`,
                    }}
                  />
                </div>
              </div>
            </div>
          </Card>
        </div>

        {/* Billing History */}
        <div className="space-y-4">
          <h3 className="text-sm font-semibold">{m.history}</h3>
          <Card className="p-6">
            <p className="text-muted-foreground text-center py-8">
              {m.noHistory}
            </p>
          </Card>
        </div>
      </div>
    </>
  )
}
