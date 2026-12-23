import * as React from "react"
import { cn } from "@/lib/utils"

function Skeleton({
  className,
  ...props
}: React.HTMLAttributes<HTMLDivElement>) {
  return (
    <div
      className={cn("animate-fit rounded-[4px] border border-border bg-secondary/60", className)}
      {...props}
    />
  )
}

export { Skeleton }
