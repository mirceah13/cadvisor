'use client'

import { BrickLoader } from '@/components/brick-loader'
import { useState } from 'react'
import { useAuth } from '@/hooks/use-auth'
import { Card } from '@/components/ui/card'
import { Button } from '@/components/ui/button'
import { DashboardNav } from '@/components/dashboard-nav'
import { PageHeader } from '@/components/page-header'
import { useMessages } from '@/lib/i18n'
import { common, label } from '@/lib/i18n/common'
import { messages as teamMessages } from '@/app/settings/team/messages'
import { messages } from './messages'

export default function ProfilePage() {
  const { user, isLoading } = useAuth()
  const [isEditing, setIsEditing] = useState(false)
  const m = useMessages(messages)
  const c = useMessages(common)
  const roles = useMessages(teamMessages).roles
  const [formData, setFormData] = useState({
    fullName: user?.name || '',
    email: user?.email || ''
  })

  if (isLoading) {
    return (
      <div className="flex min-h-screen items-center justify-center">
        <div className="text-center">
          <BrickLoader />
          <p className="mt-2 text-sm text-muted-foreground">{m.loading}</p>
        </div>
      </div>
    )
  }

  const handleSave = async () => {
    // TODO: Implement profile update API call
    setIsEditing(false)
  }

  return (
    <>
      <DashboardNav />
      <div className="assemble flex-1 space-y-6 px-4 pb-14 pt-7 sm:px-8 container max-w-3xl">
        <PageHeader
          title={m.title}
          description={m.description}
        />

        <div className="space-y-6">
          {/* Profile Information */}
          <Card className="p-6">
            <div className="flex items-center justify-between mb-4">
              <h2 className="text-base font-semibold">{m.personal}</h2>
              <Button
                variant={isEditing ? 'default' : 'outline'}
                onClick={() => isEditing ? handleSave() : setIsEditing(true)}
              >
                {isEditing ? m.saveChanges : c.actions.edit}
              </Button>
            </div>

            <div className="space-y-4">
              <div>
                <label className="block text-sm font-medium text-muted-foreground mb-1">
                  {m.fullName}
                </label>
                {isEditing ? (
                  <input
                    type="text"
                    value={formData.fullName}
                    onChange={(e) => setFormData({ ...formData, fullName: e.target.value })}
                    className="field"
                  />
                ) : (
                  <p className="text-sm text-foreground">{user?.name}</p>
                )}
              </div>

              <div>
                <label className="block text-sm font-medium text-muted-foreground mb-1">
                  {m.email}
                </label>
                <p className="text-sm text-foreground">{user?.email}</p>
                <p className="mt-1 text-xs text-muted-foreground">
                  {m.emailHint}
                </p>
              </div>

              <div>
                <label className="block text-sm font-medium text-muted-foreground mb-1">
                  {m.role}
                </label>
                <p className="text-sm text-foreground capitalize">{user?.role ? label(roles, user.role) : null}</p>
              </div>

              <div>
                <label className="block text-sm font-medium text-muted-foreground mb-1">
                  {m.organizationId}
                </label>
                <p className="text-sm text-foreground">{user?.organizationId}</p>
              </div>
            </div>
          </Card>

          {/* Security Settings */}
          <Card className="p-6">
            <h2 className="text-base font-semibold mb-4">{m.security}</h2>

            <div className="space-y-4">
              <div>
                <label className="block text-sm font-medium text-muted-foreground mb-1">
                  {m.password}
                </label>
                <Button variant="outline" asChild>
                  <a href="/settings/security">{m.changePassword}</a>
                </Button>
              </div>

              <div>
                <label className="block text-sm font-medium text-muted-foreground mb-1">
                  {m.twoFactor}
                </label>
                <p className="text-sm text-muted-foreground mb-2">
                  {m.twoFactorHint}
                </p>
                <Button variant="outline" disabled>
                  {m.enableTwoFactor}
                </Button>
              </div>
            </div>
          </Card>

          {/* Account Actions */}
          <Card className="p-6">
            <h2 className="text-base font-semibold mb-4">{m.accountActions}</h2>

            <div className="space-y-4">
              <div>
                <h3 className="text-sm font-medium mb-1">{m.deleteAccount}</h3>
                <p className="text-sm text-muted-foreground mb-2">
                  {m.deleteAccountHint}
                </p>
                <Button variant="outline" className="text-destructive border-destructive/30 hover:bg-destructive/10">
                  {m.deleteAccount}
                </Button>
              </div>
            </div>
          </Card>
        </div>
      </div>
    </>
  )
}
