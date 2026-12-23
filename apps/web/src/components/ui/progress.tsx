"use client"

import * as React from "react"
import * as ProgressPrimitive from "@radix-ui/react-progress"

import { cn } from "@/lib/utils"

const Progress = React.forwardRef<
  React.ElementRef<typeof ProgressPrimitive.Root>,
  React.ComponentPropsWithoutRef<typeof ProgressPrimitive.Root>
>(({ className, value, ...props }, ref) => (
  <ProgressPrimitive.Root
    ref={ref}
    className={cn(
      "relative h-4 w-full overflow-hidden rounded-[4px] border border-input bg-muted shadow-[inset_0_2px_0_0_hsl(var(--stud-shade))]",
      className
    )}
    {...props}
  >
    <ProgressPrimitive.Indicator
      className="brick-seams h-full w-full flex-1 bg-plate shadow-[inset_0_1px_0_0_hsl(0_0%_100%/0.45),inset_0_-2px_0_0_hsl(var(--plate-deep))] transition-transform duration-500 ease-out"
      style={{ transform: `translateX(-${100 - (value || 0)}%)` }}
    />
  </ProgressPrimitive.Root>
))
Progress.displayName = ProgressPrimitive.Root.displayName

export { Progress }
