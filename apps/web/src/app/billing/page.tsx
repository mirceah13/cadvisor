'use client'

import { useCallback, useEffect, useState } from 'react'
import { DashboardNav } from '@/components/dashboard-nav'
import { Button } from '@/components/ui/button'
import { Card } from '@/components/ui/card'
import { Badge } from '@/components/ui/badge'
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
import { useAuth } from '@/hooks/use-auth'
import { apiClient } from '@/lib/api-client'
import {
  AlertCircle,
  BarChart3,
  Calendar,
  Check,
  CheckCircle2,
  CreditCard,
  ExternalLink,
  FileText,
  Gauge,
  Layers,
  Settings2,
} from 'lucide-react'
import { PageHeader } from '@/components/page-header'
import { useFormat, useMessages } from '@/lib/i18n'
import { common } from '@/lib/i18n/common'
import { messages } from './messages'
import { DailyBars, type Day } from './daily-bars'

interface Subscription {
  id: string
  plan: string
  status: string
  trial_ends_at: string | null
  current_period_start: string
  current_period_end: string
  cancel_at_period_end?: boolean
  /** How plans are paid for here: real payments, development (no payment) or not at all */
  payments?: 'stripe' | 'mock' | 'off'
  payments_mode?: 'test' | 'live' | null
  purchasable?: string[]
  /** The organization has a record at the payment provider: its portal and invoices are there */
  managed?: boolean
  grace_ends_at?: string | null
  limits: Record<string, number>
}

interface Quantity {
  current: number
  limit: number
  percentage: number
}

interface Usage {
  usage: Record<string, Quantity>
  limits: Record<string, number>
  storage_used_gb: number
  near_limit?: string[]
}

interface Tier {
  id: string
  name: string
  price_monthly: number
  limits: Record<string, number>
  purchasable: boolean
}

interface Analytics {
  days: number
  series: Day[]
  totals: Record<string, number>
}

interface Invoice {
  id: string
  number: string | null
  date: string | null
  total: number
  currency: string
  status: string
  url: string | null
  pdf: string | null
}

const ORDER = ['trial', 'pro', 'enterprise']
// The quantities a plan limits, in the order they are shown
const QUANTITIES = ['projects', 'submissions_per_month', 'analysis_per_day', 'storage_gb', 'team_members', 'kb_sources']

export default function BillingPage() {
  const { accessToken } = useAuth()
  const [subscription, setSubscription] = useState<Subscription | null>(null)
  const [usage, setUsage] = useState<Usage | null>(null)
  const [tiers, setTiers] = useState<Tier[]>([])
  const [analytics, setAnalytics] = useState<Analytics | null>(null)
  const [days, setDays] = useState(30)
  const [invoices, setInvoices] = useState<Invoice[]>([])
  const [loading, setLoading] = useState(true)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [confirmDown, setConfirmDown] = useState<Tier | null>(null)
  const [tab, setTab] = useState('plan')
  const m = useMessages(messages)
  const c = useMessages(common)
  const fmt = useFormat()

  const payments = subscription?.payments ?? 'off'
  const paying = !!subscription?.managed && (subscription.status === 'active' || subscription.status === 'past_due')
  const trialExpired =
    subscription?.status === 'trial' && !!subscription.trial_ends_at && new Date(subscription.trial_ends_at) < new Date()
  const planName = (id: string) => m.plans[id] ?? id
  const amount = (value: number, limit = false) =>
    limit && value === -1 ? m.unlimited : fmt.number(value, { maximumFractionDigits: 2 })

  const failed = (err: any) => {
    const detail = err?.response?.data?.detail
    setError(typeof detail === 'string' ? detail : m.changeFailed)
  }

  const loadUsage = useCallback(async () => {
    setUsage(await apiClient.get<Usage>('/billing/usage'))
  }, [])

  /** What pressing a plan's button does here, or null when the plan cannot be chosen. */
  const actionFor = (tier: Tier): 'checkout' | 'change' | null => {
    if (!subscription || tier.id === subscription.plan) return null
    if (payments === 'mock') return 'change'
    if (payments !== 'stripe' || !tier.purchasable) return null
    return paying ? 'change' : 'checkout'
  }

  const choose = async (tier: Tier) => {
    const action = actionFor(tier)
    if (!action) return
    setBusy(true)
    setError('')
    setNotice('')
    try {
      if (action === 'checkout') {
        // The payment page is the provider's; the plan changes when it confirms the payment
        const { url } = await apiClient.post<{ url: string }>('/billing/checkout', { tier: tier.id })
        window.location.assign(url)
        return
      }
      const res = await apiClient.post<{ subscription: Subscription; over_limit: string[] }>('/billing/upgrade', {
        tier: tier.id,
      })
      setSubscription(res.subscription)
      setNotice(
        res.over_limit?.length
          ? m.changedOver(planName(tier.id), res.over_limit.map((name) => m.quantity[name] ?? name))
          : m.changed(planName(tier.id)),
      )
      await loadUsage()
    } catch (err: any) {
      failed(err)
    }
    setBusy(false)
  }

  const manage = async () => {
    setBusy(true)
    setError('')
    try {
      const { url } = await apiClient.post<{ url: string }>('/billing/portal', {})
      window.location.assign(url)
      return
    } catch (err: any) {
      failed(err)
    }
    setBusy(false)
  }

  useEffect(() => {
    if (!accessToken) return
    const load = async () => {
      try {
        const [subRes, usageRes, tierRes] = await Promise.all([
          apiClient.get<Subscription>('/billing/subscription'),
          apiClient.get<Usage>('/billing/usage'),
          apiClient.get<Tier[]>('/billing/tiers'),
        ])
        let current = subRes
        const query = new URLSearchParams(window.location.search)
        const back = query.get('checkout') ?? (query.get('portal') ? 'portal' : null)
        if (back && subRes.payments === 'stripe') {
          // Back from the provider's page: ask it how things stand, in case its own message is late
          if (back !== 'cancelled') {
            current = await apiClient.post<Subscription>('/billing/sync', {}).catch(() => subRes)
          }
          setNotice(
            back === 'cancelled'
              ? m.checkoutCancelled
              : back === 'success'
                ? current.status === 'active'
                  ? m.checkoutDone(m.plans[current.plan] ?? current.plan)
                  : m.checkoutPending
                : '',
          )
          window.history.replaceState(null, '', window.location.pathname)
        }
        setSubscription(current)
        setUsage(usageRes)
        setTiers([...tierRes].sort((a, b) => ORDER.indexOf(a.id) - ORDER.indexOf(b.id)))
        if (current.managed) {
          // Only someone who manages billing may read invoices; for anyone else the list stays empty
          apiClient
            .get<{ invoices: Invoice[] }>('/billing/invoices')
            .then((r) => setInvoices(r.invoices ?? []))
            .catch(() => setInvoices([]))
        }
      } catch (err) {
        console.error('Failed to fetch billing info:', err)
      } finally {
        setLoading(false)
      }
    }
    load()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [accessToken])

  useEffect(() => {
    if (!accessToken) return
    let current = true
    apiClient
      .get<Analytics>(
        `/billing/analytics?days=${days}&tz=${encodeURIComponent(Intl.DateTimeFormat().resolvedOptions().timeZone || 'UTC')}`,
      )
      .then((r) => current && setAnalytics(r))
      .catch(() => current && setAnalytics(null))
    return () => {
      current = false
    }
  }, [accessToken, days])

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

  const barColor = (percentage: number) =>
    percentage >= 90 ? 'bg-destructive' : percentage >= 70 ? 'bg-chart-5' : 'bg-plate'
  const currentIndex = ORDER.indexOf(subscription?.plan ?? 'trial')

  return (
    <>
      <DashboardNav />
      <div className="assemble flex-1 space-y-6 px-4 pb-14 pt-7 sm:px-8 container max-w-5xl">
        <PageHeader title={m.title} description={m.description} />

        {notice && (
          <div role="status" className="rounded-md border bg-card px-4 py-3 text-sm">
            {notice}
          </div>
        )}
        {error && (
          <div role="alert" className="rounded-md border border-destructive/60 bg-destructive/10 px-4 py-3 text-sm">
            {error}
          </div>
        )}
        {subscription?.status === 'past_due' && (
          <div role="alert" className="rounded-md border-2 border-destructive/60 bg-destructive/10 px-4 py-3 text-sm">
            <p className="font-semibold">
              <AlertCircle className="mr-2 inline h-4 w-4" aria-hidden="true" />
              {m.paymentFailed}
            </p>
            <p className="mt-1">
              {subscription.grace_ends_at && new Date(subscription.grace_ends_at) > new Date()
                ? m.graceUntil(fmt.date(subscription.grace_ends_at))
                : m.graceOver}
            </p>
          </div>
        )}

        <Tabs value={tab} onValueChange={setTab} className="space-y-6">
          <TabsList className="w-full">
            <TabsTrigger value="plan" className="flex-1">
              <Layers className="mr-2 h-4 w-4" aria-hidden="true" />
              {m.tabs.plan}
            </TabsTrigger>
            <TabsTrigger value="usage" className="flex-1">
              <Gauge className="mr-2 h-4 w-4" aria-hidden="true" />
              {m.tabs.usage}
            </TabsTrigger>
            <TabsTrigger value="analytics" className="flex-1">
              <BarChart3 className="mr-2 h-4 w-4" aria-hidden="true" />
              {m.tabs.analytics}
            </TabsTrigger>
            <TabsTrigger value="invoices" className="flex-1">
              <FileText className="mr-2 h-4 w-4" aria-hidden="true" />
              {m.tabs.invoices}
            </TabsTrigger>
          </TabsList>

          {/* ------------------------------------------------------------ Plan */}
          <TabsContent value="plan" className="space-y-6">
            <Card className="p-6">
              <div className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
                <div>
                  <div className="mb-2 flex flex-wrap items-center gap-3">
                    <h3 className="text-xl font-semibold">{m.currentPlan}</h3>
                    <Badge variant="secondary">{planName(subscription?.plan ?? 'trial')}</Badge>
                    {subscription?.status === 'active' && (
                      <Badge variant="outline" className="gap-1">
                        <CheckCircle2 className="h-3 w-3" />
                        {c.status.active}
                      </Badge>
                    )}
                  </div>
                  {subscription?.trial_ends_at && (
                    <p className="text-sm text-muted-foreground">
                      {trialExpired
                        ? m.trialEnded(fmt.date(subscription.trial_ends_at))
                        : m.trialEnds(fmt.date(subscription.trial_ends_at))}
                    </p>
                  )}
                  {trialExpired && <p className="mt-1 text-sm text-destructive">{m.trialOver}</p>}
                  {subscription?.status === 'cancelled' && <p className="mt-1 text-sm text-destructive">{m.planEnded}</p>}
                  {subscription?.current_period_end &&
                    subscription.status !== 'trial' &&
                    subscription.status !== 'cancelled' && (
                      <p className="text-sm text-muted-foreground">
                        <Calendar className="mr-1 inline h-3 w-3" />
                        {subscription.cancel_at_period_end
                          ? m.endsOn(fmt.date(subscription.current_period_end))
                          : m.renews(fmt.date(subscription.current_period_end))}
                      </p>
                    )}
                </div>
                {subscription?.managed && payments === 'stripe' && (
                  <Button onClick={manage} disabled={busy}>
                    <Settings2 className="mr-2 h-4 w-4" />
                    {m.manage}
                  </Button>
                )}
              </div>
              {paying && <p className="mt-3 text-sm text-muted-foreground">{m.manageHint}</p>}
            </Card>

            <div className="space-y-3">
              <h3 className="text-sm font-semibold">{m.plansHeading}</h3>
              <div className="grid gap-4 md:grid-cols-3">
                {tiers.map((tier) => {
                  const here = tier.id === subscription?.plan
                  const action = actionFor(tier)
                  const down = ORDER.indexOf(tier.id) < currentIndex
                  return (
                    <Card key={tier.id} className={`flex flex-col p-5 ${here ? 'border-2 border-primary' : ''}`}>
                      <div className="flex items-center justify-between gap-2">
                        <h4 className="text-lg font-semibold">{planName(tier.id)}</h4>
                        {here && <Badge variant="secondary">{m.current}</Badge>}
                      </div>
                      <p className="mt-1 text-2xl font-semibold">
                        {tier.price_monthly === 0 ? m.free : m.price(fmt.number(tier.price_monthly))}
                      </p>
                      <p className="text-sm text-muted-foreground">{m.planNote[tier.id] ?? ''}</p>
                      <ul className="mt-4 flex-1 space-y-1.5 text-sm">
                        {QUANTITIES.map((name) => (
                          <li key={name} className="flex items-start gap-2">
                            <Check className="mt-0.5 h-4 w-4 shrink-0 text-muted-foreground" aria-hidden="true" />
                            <span>
                              {m.limitLine[name]?.(amount(tier.limits[`max_${name}`] ?? 0, true)) ?? name}
                            </span>
                          </li>
                        ))}
                        <li className="flex items-start gap-2">
                          <Check className="mt-0.5 h-4 w-4 shrink-0 text-muted-foreground" aria-hidden="true" />
                          <span>{m.limitLine.file_size_mb(amount(tier.limits.max_file_size_mb ?? 0))}</span>
                        </li>
                      </ul>
                      <div className="mt-5">
                        {here ? (
                          <Button variant="outline" disabled className="w-full">
                            {m.current}
                          </Button>
                        ) : action ? (
                          <Button
                            className="w-full"
                            variant={down ? 'outline' : 'default'}
                            disabled={busy}
                            onClick={() => (down ? setConfirmDown(tier) : choose(tier))}
                          >
                            {!down && <CreditCard className="mr-2 h-4 w-4" />}
                            {down ? m.moveDownTo(planName(tier.id)) : m.upgradeTo(planName(tier.id))}
                          </Button>
                        ) : (
                          <p className="text-center text-sm text-muted-foreground">
                            {tier.id === 'trial' && payments === 'stripe' ? m.trialViaCancel : m.notOnline}
                          </p>
                        )}
                      </div>
                    </Card>
                  )
                })}
              </div>
            </div>

            <Card className="p-5 text-sm">
              <h3 className="mb-1 font-semibold">{m.paymentsHeading}</h3>
              <p className="text-muted-foreground">
                {payments === 'stripe'
                  ? subscription?.payments_mode === 'live'
                    ? m.paymentsStripeLive
                    : m.paymentsStripeTest
                  : payments === 'mock'
                    ? m.paymentsMock
                    : m.paymentsOff}
              </p>
            </Card>
          </TabsContent>

          {/* ----------------------------------------------------------- Usage */}
          <TabsContent value="usage" className="space-y-4">
            {!!usage?.near_limit?.length && (
              <p role="status" className="text-sm text-destructive">
                <AlertCircle className="mr-1 inline h-4 w-4" aria-hidden="true" />
                {m.nearLimit(usage.near_limit.map((name) => m.quantity[name] ?? name))}
              </p>
            )}
            <Card className="p-6">
              <div className="space-y-6">
                {QUANTITIES.map((name) => {
                  const q = usage?.usage?.[name]
                  if (!q) return null
                  const unlimited = q.limit === -1
                  // Storage is counted in whole GB for the limit; show what is really used
                  const used = name === 'storage_gb' ? (usage?.storage_used_gb ?? q.current) : q.current
                  const percentage = unlimited || !q.limit ? 0 : Math.min((used / q.limit) * 100, 100)
                  return (
                    <div key={name}>
                      <div className="mb-2 flex items-center justify-between gap-3">
                        <span className="text-sm font-medium">{m.usageLabel[name] ?? name}</span>
                        <span className="text-sm text-muted-foreground">
                          {name === 'storage_gb'
                            ? `${fmt.number(used, { minimumFractionDigits: 2, maximumFractionDigits: 2 })} GB`
                            : amount(used)}
                          {' / '}
                          {unlimited ? m.unlimited : `${amount(q.limit)}${name === 'storage_gb' ? ' GB' : ''}`}
                        </span>
                      </div>
                      {unlimited ? (
                        <p className="text-xs text-muted-foreground">{m.noLimit}</p>
                      ) : (
                        <div
                          role="progressbar"
                          aria-label={m.usageLabel[name] ?? name}
                          aria-valuemin={0}
                          aria-valuemax={100}
                          aria-valuenow={Math.round(percentage)}
                          className="h-3 w-full overflow-hidden rounded-[3px] border border-input bg-muted shadow-[inset_0_2px_0_0_hsl(var(--stud-shade))]"
                        >
                          <div
                            className={`brick-seams h-full rounded-[1px] transition-all ${barColor(percentage)}`}
                            style={{ width: `${percentage}%` }}
                          />
                        </div>
                      )}
                    </div>
                  )
                })}
              </div>
            </Card>
            <p className="text-sm text-muted-foreground">
              {m.fileCap(amount(usage?.limits?.max_file_size_mb ?? 0))}
            </p>
          </TabsContent>

          {/* ------------------------------------------------------- Analytics */}
          <TabsContent value="analytics" className="space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <h3 className="text-sm font-semibold">{m.analyticsHeading(days)}</h3>
              <div role="group" aria-label={m.range} className="flex gap-2">
                {[7, 30, 90].map((n) => (
                  <Button key={n} size="sm" variant={n === days ? 'default' : 'outline'} onClick={() => setDays(n)}>
                    {m.lastDays(n)}
                  </Button>
                ))}
              </div>
            </div>
            {analytics ? (
              <>
                <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
                  {(
                    [
                      ['analyses', amount(analytics.totals.analyses)],
                      ['findings', amount(analytics.totals.findings)],
                      ['cost_usd', `$${fmt.number(analytics.totals.cost_usd, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`],
                      ['submissions', amount(analytics.totals.submissions)],
                    ] as const
                  ).map(([key, value]) => (
                    <Card key={key} className="p-4">
                      <p className="text-sm text-muted-foreground">{m.measure[key]}</p>
                      <p className="mt-1 text-2xl font-semibold">{value}</p>
                    </Card>
                  ))}
                </div>
                <div className="grid gap-4 lg:grid-cols-2">
                  <DailyBars title={m.chart.analyses} series={analytics.series} field="analyses" />
                  <DailyBars title={m.chart.cost_usd} series={analytics.series} field="cost_usd" prefix="$" decimals={2} />
                  <DailyBars title={m.chart.submissions} series={analytics.series} field="submissions" />
                  <DailyBars title={m.chart.upload_mb} series={analytics.series} field="upload_mb" suffix=" MB" decimals={2} />
                </div>
                <p className="text-sm text-muted-foreground">{m.analyticsNote}</p>
              </>
            ) : (
              <Card className="p-6">
                <p className="py-8 text-center text-muted-foreground">{m.analyticsUnavailable}</p>
              </Card>
            )}
          </TabsContent>

          {/* -------------------------------------------------------- Invoices */}
          <TabsContent value="invoices" className="space-y-4">
            <Card className="p-6">
              {invoices.length === 0 ? (
                <p className="py-8 text-center text-muted-foreground">
                  {payments === 'stripe' ? m.noHistory : m.noHistoryNoPayments}
                </p>
              ) : (
                <ul className="divide-y">
                  {invoices.map((invoice) => (
                    <li key={invoice.id} className="flex flex-wrap items-center justify-between gap-x-4 gap-y-1 py-3 text-sm">
                      <span className="flex min-w-0 items-center gap-2">
                        <FileText className="h-4 w-4 shrink-0 text-muted-foreground" aria-hidden="true" />
                        <span className="font-medium">{invoice.number ?? invoice.id}</span>
                        {invoice.date && <span className="text-muted-foreground">{fmt.date(invoice.date)}</span>}
                      </span>
                      <span className="flex items-center gap-3">
                        <span>
                          {fmt.number(invoice.total, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}{' '}
                          {invoice.currency}
                        </span>
                        <Badge variant={invoice.status === 'paid' ? 'outline' : 'secondary'}>
                          {m.invoiceStatus[invoice.status] ?? invoice.status}
                        </Badge>
                        {(invoice.pdf ?? invoice.url) && (
                          <a
                            href={(invoice.pdf ?? invoice.url) as string}
                            target="_blank"
                            rel="noopener noreferrer"
                            className="inline-flex items-center gap-1 underline underline-offset-2"
                          >
                            {m.invoiceOpen}
                            <ExternalLink className="h-3 w-3" aria-hidden="true" />
                          </a>
                        )}
                      </span>
                    </li>
                  ))}
                </ul>
              )}
            </Card>
            {subscription?.managed && payments === 'stripe' && (
              <Button variant="outline" onClick={manage} disabled={busy}>
                <Settings2 className="mr-2 h-4 w-4" />
                {m.manage}
              </Button>
            )}
          </TabsContent>
        </Tabs>
      </div>

      <AlertDialog open={!!confirmDown} onOpenChange={(open) => !open && setConfirmDown(null)}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>{confirmDown ? m.moveDownTitle(planName(confirmDown.id)) : ''}</AlertDialogTitle>
            <AlertDialogDescription>
              {paying ? m.moveDownBodyPaid : m.moveDownBody}
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel>{c.actions.cancel}</AlertDialogCancel>
            <AlertDialogAction
              onClick={() => {
                const tier = confirmDown
                setConfirmDown(null)
                if (tier) choose(tier)
              }}
            >
              {confirmDown ? m.moveDownTo(planName(confirmDown.id)) : ''}
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </>
  )
}
