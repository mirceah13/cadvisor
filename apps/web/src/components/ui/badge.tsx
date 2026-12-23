import * as React from "react"
import { cva, type VariantProps } from "class-variance-authority"
import { cn } from "@/lib/utils"

const badgeVariants = cva(
  "inline-flex items-center gap-1 rounded-[3px] border px-2 py-0.5 text-[11px] font-semibold uppercase leading-4 tracking-wide shadow-[inset_0_1px_0_0_hsl(var(--gloss)/var(--gloss-alpha))] transition-colors",
  {
    variants: {
      variant: {
        default:
          "border-foreground/20 bg-primary-deep text-primary-foreground",
        secondary:
          "border-foreground/20 bg-secondary text-secondary-foreground",
        destructive:
          "border-foreground/20 bg-destructive text-destructive-foreground",
        outline: "border-input bg-card text-foreground",
        success: "border-success/40 bg-success/15 text-success",
        warning: "border-warning/40 bg-warning/15 text-warning",
        info: "border-info/40 bg-info/15 text-info",
        plate: "border-plate-deep bg-plate text-plate-foreground",
      },
    },
    defaultVariants: {
      variant: "default",
    },
  }
)

export interface BadgeProps
  extends React.HTMLAttributes<HTMLDivElement>,
    VariantProps<typeof badgeVariants> {}

function Badge({ className, variant, ...props }: BadgeProps) {
  return (
    <div className={cn(badgeVariants({ variant }), className)} {...props} />
  )
}

export { Badge, badgeVariants }
