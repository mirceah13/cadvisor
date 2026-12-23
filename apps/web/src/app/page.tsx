import { LoadingLink } from '@/components/loading-link'
import { Logo } from '@/components/logo'
import { Button } from '@/components/ui/button'
import { ThemeToggle } from '@/components/theme-toggle'
import { FormatsScene, HeroScene } from '@/components/landing/brick-scene'
import { Reveal, Tilt } from '@/components/landing/motion'
import {
  ArrowRight,
  Building2,
  Check,
  FileSearch,
  FileText,
  ScanSearch,
  ShieldCheck,
  AlertTriangle,
  Upload,
  Users,
} from 'lucide-react'

const tan = 'bg-tan text-plate-foreground [--lip-color:var(--tan-deep)]'
const ivory = 'bg-card text-card-foreground'
const terracotta = 'bg-primary-deep text-primary-foreground [--lip-color:var(--primary-lip)]'
const brown = 'bg-brown text-brown-foreground [--lip-color:var(--edge)] dark:[--lip-color:var(--input)]'

/* The review pipeline. The numbers match the courses of the building in the hero. */
const steps = [
  { n: '01', title: 'Upload the package', detail: 'IFC, DXF, PDF, DOCX', icon: Upload, face: tan, lip: 'hsl(var(--tan-deep))' },
  { n: '02', title: 'Extract what matters', detail: 'Geometry, rooms, text', icon: ScanSearch, face: terracotta, lip: 'hsl(var(--primary-lip))' },
  { n: '03', title: 'Check against the codes', detail: 'RAG + rules engine', icon: FileSearch, face: brown, lip: 'hsl(20 20% 8%)' },
  { n: '04', title: 'Review the findings', detail: 'Human in the loop', icon: Users, face: ivory, lip: 'hsl(var(--edge))' },
  { n: '05', title: 'Issue the report', detail: 'Citations and evidence', icon: FileText, face: tan, lip: 'hsl(var(--tan-deep))' },
]

/* Features laid in running bond: spans alternate so seams never line up. */
const features = [
  { title: 'Multi-Tenant SaaS', body: 'Organizations, Projects, and Submissions with role-based access control', icon: Building2, span: 'md:col-span-5', face: tan },
  { title: 'CAD & Document Analysis', body: 'Support for IFC, DXF, PDF, DOCX with intelligent extraction', icon: ScanSearch, span: 'md:col-span-7', face: ivory },
  { title: 'AI-Powered Validation', body: 'RAG + rules engine with local LLMs for compliance checking', icon: FileSearch, span: 'md:col-span-7', face: terracotta },
  { title: 'Human-in-the-Loop', body: 'Review workflow with feedback learning for continuous improvement', icon: Users, span: 'md:col-span-5', face: ivory },
  { title: 'Compliance Reports', body: 'PDF reports with citations, evidence, and detailed findings', icon: FileText, span: 'md:col-span-4', face: ivory },
  { title: 'Enterprise Security', body: 'RBAC, audit logs, secure file handling, and data isolation', icon: ShieldCheck, span: 'md:col-span-8', face: brown },
]

/* Callouts around the hero scene, timed to the build */
const chips = [
  { text: 'Package uploaded', pos: 'left-[2%] top-[70%] sm:left-[4%]', delay: '0.5s', face: ivory },
  { text: 'Checked against the codes', pos: 'right-[0%] top-[26%] sm:right-[2%]', delay: '1.5s', face: tan },
  { text: 'Report issued', pos: 'left-[8%] top-[10%] sm:left-[14%]', delay: '2.6s', face: terracotta },
]

export default function Home() {
  return (
    <div className="flex min-h-screen flex-col overflow-x-clip">
      {/* Header */}
      <header className="sticky top-0 z-50 w-full border-b border-border bg-background">
        <div className="container flex h-16 items-center justify-between px-4 sm:px-8">
          <LoadingLink href="/" className="flex items-center rounded-[4px]">
            <Logo width={34} height={34} showText={true} compact />
          </LoadingLink>
          <nav className="flex items-center gap-1.5 sm:gap-3">
            <ThemeToggle />
            <Button variant="ghost" asChild>
              <LoadingLink href="/auth/login">Login</LoadingLink>
            </Button>
            <Button asChild>
              <LoadingLink href="/auth/signup">Sign Up</LoadingLink>
            </Button>
          </nav>
        </div>
      </header>

      <main className="flex-1">
        {/* Hero: the claim on the left, a building assembling itself on the right */}
        <section className="container px-4 pt-10 sm:px-8 md:pt-14">
          <div className="grid items-center gap-4 lg:grid-cols-[1fr_1.1fr] lg:gap-2">
            <div className="assemble relative z-10 max-w-xl">
              <p className="mb-6 inline-flex items-center gap-2 rounded-[3px] border border-tan-deep bg-secondary px-2.5 py-1 text-xs font-bold uppercase tracking-[0.12em] text-secondary-foreground">
                <span className="h-2 w-2 rounded-full bg-plate" aria-hidden="true" />
                AI-Powered Building Compliance Platform
              </p>
              <h1 className="font-display text-[2.7rem] font-extrabold leading-[1] tracking-tight sm:text-6xl xl:text-[4.6rem]">
                Validate building submissions,{' '}
                <span className="relative whitespace-nowrap">
                  <span className="relative z-10">piece by piece</span>
                  <span
                    className="absolute inset-x-[-0.12em] bottom-[0.06em] z-0 h-[0.34em] rounded-[3px] bg-plate"
                    aria-hidden="true"
                  />
                </span>
                .
              </h1>
              <p className="mt-6 text-lg leading-8 text-muted-foreground">
                CADVisor helps construction companies validate building submission packages
                against standards, legal norms, and internal guidelines using AI-powered analysis
                and human-in-the-loop review.
              </p>
              <div className="mt-9 flex flex-wrap items-center gap-4">
                <Button size="lg" asChild>
                  <LoadingLink href="/auth/signup">
                    Start Free Trial
                    <ArrowRight />
                  </LoadingLink>
                </Button>
                <Button size="lg" variant="outline" asChild>
                  <LoadingLink href="#how">See how it works</LoadingLink>
                </Button>
              </div>
              <p className="mt-6 text-sm text-muted-foreground">
                14-day free trial · No credit card required · Cancel anytime
              </p>
            </div>

            <div className="relative">
              <HeroScene />
              <div aria-hidden="true">
                {chips.map(({ text, pos, delay, face }) => (
                  <span
                    key={text}
                    className={`l3d-chip brick brick-thick hidden items-center gap-2 rounded-md px-3 py-2 text-sm font-bold min-[420px]:inline-flex ${face} ${pos}`}
                    style={{ animationDelay: `${delay}, ${delay}` }}
                  >
                    <Check className="h-4 w-4" />
                    {text}
                  </span>
                ))}
              </div>
            </div>
          </div>
        </section>

        {/* Formats: one brick per file type */}
        <section className="container px-4 pb-6 pt-2 sm:px-8">
          <Reveal className="text-center">
            <p className="l3d-rise text-xs font-bold uppercase tracking-[0.14em] text-muted-foreground">
              Reads the files your team already produces
            </p>
            <FormatsScene formats={['IFC', 'DXF', 'PDF', 'DOCX']} />
          </Reveal>
        </section>

        {/* How it works: five slabs on a moving rail */}
        <section id="how" className="scroll-mt-20 border-y border-border bg-muted/60 py-20 lg:py-24">
          <div className="container px-4 sm:px-8">
            <Reveal>
              <div className="l3d-rise mb-14 max-w-2xl">
                <h2 className="font-display text-3xl font-extrabold tracking-tight lg:text-5xl">
                  From upload to signed-off report
                </h2>
                <p className="mt-3 text-base text-muted-foreground">
                  Five steps, each one seated on the last. A reviewer stays in the loop before anything is issued.
                </p>
              </div>
              <ol className="grid gap-x-3 gap-y-8 sm:grid-cols-2 lg:grid-cols-5">
                {steps.map(({ n, title, detail, icon: Icon, face, lip }, i) => (
                  <li key={n} className="l3d-rise" style={{ ['--i' as string]: i + 1 }}>
                    <div
                      className={`l3d-slab flex h-full flex-col gap-6 rounded-md border border-black/10 p-5 ${face}`}
                      style={{ ['--lipc' as string]: lip }}
                    >
                      <div className="l3d-slab-num flex items-center justify-between">
                        <span className="font-display text-4xl font-extrabold leading-none tabular">{n}</span>
                        <Icon className="h-6 w-6 opacity-80" aria-hidden="true" />
                      </div>
                      <div>
                        <h3 className="font-display text-lg font-bold leading-tight">{title}</h3>
                        <p className="mt-1 text-sm font-medium opacity-75">{detail}</p>
                      </div>
                    </div>
                  </li>
                ))}
              </ol>
              <div className="l3d-rise mt-8" style={{ ['--i' as string]: 6 }} aria-hidden="true">
                <div className="l3d-rail h-6 rounded-md border border-plate-deep" />
              </div>
            </Reveal>
          </div>
        </section>

        {/* Features: a wall whose pieces lean toward the pointer */}
        <section id="features" className="container scroll-mt-20 px-4 py-20 sm:px-8 lg:py-28">
          <Reveal>
            <div className="l3d-rise mb-10 flex flex-col gap-3 md:flex-row md:items-end md:justify-between">
              <h2 className="font-display text-3xl font-extrabold tracking-tight lg:text-5xl">
                Powerful Features
              </h2>
              <p className="max-w-md text-base text-muted-foreground md:text-right">
                Everything you need to streamline building compliance validation
              </p>
            </div>
            <div className="grid gap-x-[6px] gap-y-[12px] md:grid-cols-12">
              {features.map(({ title, body, icon: Icon, span, face }, i) => (
                <div key={title} className={`l3d-rise ${span}`} style={{ ['--i' as string]: i + 1 }}>
                  <Tilt className={`brick brick-thick relative flex h-full gap-5 rounded-md p-6 lg:p-7 ${face}`}>
                    <span
                      className="l3d-depth-2 l3d-knob flex h-12 w-12 shrink-0 items-center justify-center rounded-full border border-black/15 bg-plate text-plate-foreground"
                      style={{ ['--knob-lip' as string]: 'hsl(var(--plate-deep))' }}
                    >
                      <Icon className="h-6 w-6" aria-hidden="true" />
                    </span>
                    <article className="l3d-depth-1">
                      <h3 className="mb-1.5 font-display text-xl font-bold leading-tight">{title}</h3>
                      <p className="text-sm leading-relaxed opacity-80">{body}</p>
                    </article>
                  </Tilt>
                </div>
              ))}
            </div>
          </Reveal>
        </section>

        {/* Disclaimer: a plain plate, no drama */}
        <section className="border-y border-tan-deep bg-secondary text-secondary-foreground">
          <div className="container flex gap-4 px-4 py-6 sm:px-8">
            <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0" aria-hidden="true" />
            <div className="max-w-4xl">
              <h2 className="mb-1 font-display text-base font-bold">Important Disclaimer</h2>
              <p className="text-sm leading-relaxed opacity-90">
                CADVisor provides decision-support suggestions and does not replace certified
                engineering or legal review. This system is not a legal authority or certified
                compliance body. Always consult with qualified professionals for final approval.
              </p>
            </div>
          </div>
        </section>

        {/* Closing: a still orange plate */}
        <section className="baseplate-strong relative border-t border-plate-deep bg-plate">
          <div className="container relative px-4 py-20 sm:px-8 lg:py-28">
            <Reveal>
              <div className="l3d-rise brick brick-thick mx-auto max-w-2xl rounded-md bg-tan p-8 text-center text-plate-foreground [--lip-color:var(--tan-deep)] sm:p-12">
                <h2 className="font-display text-3xl font-extrabold tracking-tight sm:text-4xl">
                  Start your first review today
                </h2>
                <p className="mx-auto mt-3 max-w-md text-base opacity-80">
                  14-day free trial · No credit card required · Cancel anytime
                </p>
                <div className="mt-8 flex flex-wrap items-center justify-center gap-4">
                  <Button size="lg" asChild>
                    <LoadingLink href="/auth/signup">
                      Start Free Trial
                      <ArrowRight />
                    </LoadingLink>
                  </Button>
                  <Button size="lg" variant="outline" asChild>
                    <LoadingLink href="/auth/login">Login</LoadingLink>
                  </Button>
                </div>
              </div>
            </Reveal>
          </div>
        </section>
      </main>

      {/* Footer */}
      <footer className="border-t border-plate-deep bg-brown py-6 text-brown-foreground">
        <div className="container flex flex-col items-center justify-between gap-2 px-4 text-sm font-medium sm:flex-row sm:px-8">
          <Logo width={24} height={24} showText={false} tone="plate" />
          <p>&copy; {new Date().getFullYear()} CADVisor. All rights reserved.</p>
        </div>
      </footer>
    </div>
  )
}
