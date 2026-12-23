'use client'

/** Page content assembles: each direct child snaps into place in turn. */
export function PageTransition({ children }: { children: React.ReactNode }) {
  return <div className="assemble">{children}</div>
}
