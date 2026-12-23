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
import { format } from 'date-fns'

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
      setUpgradeError(typeof detail === 'string' ? detail : 'Could not change the plan. Please try again.')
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
          title="Billing & Subscription"
          description="Manage your subscription and monitor usage"
        />

        {/* Current Plan */}
        <Card className="p-6">
          <div className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
            <div>
              <div className="flex items-center gap-3 mb-2">
                <h3 className="text-xl font-semibold">Current Plan</h3>
                <Badge variant="secondary">
                  {subscription?.plan ? subscription.plan.charAt(0).toUpperCase() + subscription.plan.slice(1) : 'Trial'}
                </Badge>
                {subscription?.status === 'active' && (
                  <Badge variant="outline" className="gap-1">
                    <CheckCircle2 className="h-3 w-3" />
                    Active
                  </Badge>
                )}
              </div>
              {subscription?.trial_ends_at && (
                <p className="text-sm text-muted-foreground">
                  Trial {trialExpired ? 'ended' : 'ends'} on {format(new Date(subscription.trial_ends_at), 'PPP')}
                </p>
              )}
              {trialExpired && (
                <p className="text-sm text-destructive mt-1">
                  Your trial has ended. You can still view everything, but creating projects, submissions
                  and analyses needs a paid plan.
                </p>
              )}
              {upgradeError && <p className="text-sm text-destructive mt-1">{upgradeError}</p>}
              {subscription?.current_period_end && (
                <p className="text-sm text-muted-foreground">
                  <Calendar className="inline h-3 w-3 mr-1" />
                  Renews on {format(new Date(subscription.current_period_end), 'PPP')}
                </p>
              )}
            </div>
            <div className="flex gap-2">
              {upgradeTarget && (
                <Button onClick={upgrade} disabled={upgrading}>
                  <CreditCard className="mr-2 h-4 w-4" />
                  {upgrading ? 'Upgrading…' : `Upgrade to ${upgradeTarget.name}`}
                </Button>
              )}
            </div>
          </div>
        </Card>

        {/* Usage */}
        <div className="space-y-4">
          <h3 className="text-sm font-semibold">Usage This Month</h3>
          
          <Card className="p-6">
            <div className="space-y-6">
              {/* Projects */}
              <div>
                <div className="flex items-center justify-between mb-2">
                  <span className="text-sm font-medium">Projects</span>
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
                  <span className="text-sm font-medium">Submissions</span>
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
                  <span className="text-sm font-medium">Storage</span>
                  <span className="text-sm text-muted-foreground">
                    {usage?.storage_used_gb?.toFixed(2) || 0} GB /{' '}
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
          <h3 className="text-sm font-semibold">Billing History</h3>
          <Card className="p-6">
            <p className="text-muted-foreground text-center py-8">
              No billing history available yet
            </p>
          </Card>
        </div>
      </div>
    </>
  )
}
