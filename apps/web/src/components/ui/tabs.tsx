"use client"

import * as React from "react"
import * as TabsPrimitive from "@radix-ui/react-tabs"

import { cn } from "@/lib/utils"

const Tabs = TabsPrimitive.Root

const TabsList = React.forwardRef<
  React.ElementRef<typeof TabsPrimitive.List>,
  React.ComponentPropsWithoutRef<typeof TabsPrimitive.List>
>(({ className, ...props }, ref) => (
  <TabsPrimitive.List
    ref={ref}
    className={cn(
      "no-scrollbar inline-flex h-11 max-w-full items-end justify-start gap-1 overflow-x-auto rounded-md border border-tan-deep bg-secondary px-1.5 pb-[7px] pt-2 text-secondary-foreground shadow-[inset_0_2px_0_0_hsl(var(--stud-shade))]",
      className
    )}
    {...props}
  />
))
TabsList.displayName = TabsPrimitive.List.displayName

const TabsTrigger = React.forwardRef<
  React.ElementRef<typeof TabsPrimitive.Trigger>,
  React.ComponentPropsWithoutRef<typeof TabsPrimitive.Trigger>
>(({ className, ...props }, ref) => (
  <TabsPrimitive.Trigger
    ref={ref}
    className={cn(
      "relative inline-flex items-center justify-center gap-1.5 whitespace-nowrap rounded-[4px] border border-transparent px-3 py-1 text-sm font-semibold text-secondary-foreground/75 transition-[transform,background-color,color,box-shadow] duration-100 hover:text-secondary-foreground disabled:pointer-events-none disabled:opacity-50 data-[state=active]:-translate-y-[2px] data-[state=active]:border-edge data-[state=active]:bg-card data-[state=active]:text-foreground data-[state=active]:shadow-[inset_0_1px_0_0_hsl(var(--gloss)/var(--gloss-alpha)),0_3px_0_0_hsl(var(--tan-deep))] dark:data-[state=active]:border-input dark:data-[state=active]:shadow-[inset_0_1px_0_0_hsl(var(--gloss)/var(--gloss-alpha)),0_3px_0_0_hsl(var(--edge))]",
      className
    )}
    {...props}
  />
))
TabsTrigger.displayName = TabsPrimitive.Trigger.displayName

const TabsContent = React.forwardRef<
  React.ElementRef<typeof TabsPrimitive.Content>,
  React.ComponentPropsWithoutRef<typeof TabsPrimitive.Content>
>(({ className, ...props }, ref) => (
  <TabsPrimitive.Content
    ref={ref}
    className={cn(
      "mt-4 data-[state=active]:animate-snap",
      className
    )}
    {...props}
  />
))
TabsContent.displayName = TabsPrimitive.Content.displayName

export { Tabs, TabsList, TabsTrigger, TabsContent }
