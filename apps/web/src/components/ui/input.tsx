import * as React from "react"

import { cn } from "@/lib/utils"

export interface InputProps
  extends React.InputHTMLAttributes<HTMLInputElement> {}

const Input = React.forwardRef<HTMLInputElement, InputProps>(
  ({ className, type, ...props }, ref) => {
    return (
      <input
        type={type}
        className={cn(
          "slot flex w-full px-3 py-2 text-sm transition-[border-color,box-shadow] placeholder:text-muted-foreground/80 hover:border-tan-deep focus-visible:border-ring focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring/35 disabled:cursor-not-allowed disabled:opacity-50 h-10 file:mr-3 file:rounded-[3px] file:border file:border-tan-deep file:bg-secondary file:px-2 file:py-0.5 file:text-xs file:font-semibold file:text-secondary-foreground",
          className
        )}
        ref={ref}
        {...props}
      />
    )
  }
)
Input.displayName = "Input"

export { Input }
