import { LoadingLink } from '@/components/loading-link'
import { Logo } from '@/components/logo'
import { Button } from '@/components/ui/button'
import { ThemeToggle } from '@/components/theme-toggle'
import {
  ArrowRight,
  Building2,
  FileSearch,
  FileText,
  ScanSearch,
  ShieldCheck,
  AlertTriangle,
  Upload,
  Users,
} from 'lucide-react'

/* The review pipeline, bottom course first. Each step is one brick in the hero stack. */
const pipeline = [
  {
    step: '01',
    title: 'Upload the package',
    detail: 'IFC, DXF, PDF, DOCX',
    icon: Upload,
    face: 'bg-tan text-plate-foreground [--lip-color:var(--tan-deep)]',
    shift: 'sm:mr-10',
    studs: 6,
  },
  {
    step: '02',
    title: 'Extract what matters',
    detail: 'Geometry, rooms, text',
    icon: ScanSearch,
    face: 'bg-card text-card-foreground',
    shift: 'sm:ml-14',
    studs: 5,
  },
  {
    step: '03',
    title: 'Check against the codes',
    detail: 'RAG + rules engine',
    icon: FileSearch,
    face: 'bg-primary-deep text-primary-foreground [--lip-color:var(--primary-lip)]',
    shift: 'sm:mr-16',
    studs: 5,
  },
  {
    step: '04',
    title: 'Review the findings',
    detail: 'Human in the loop',
    icon: Users,
    face: 'bg-brown text-brown-foreground [--lip-color:var(--edge)] dark:[--lip-color:var(--input)]',
    shift: 'sm:ml-8',
    studs: 4,
  },
  {
    step: '05',
    title: 'Issue the report',
    detail: 'Citations and evidence',
    icon: FileText,
    face: 'bg-tan text-plate-foreground [--lip-color:var(--tan-deep)]',
    shift: 'sm:ml-24 sm:mr-6',
    studs: 3,
  },
]

/* Features laid as a wall in running bond: spans alternate so seams never line up. */
const features = [
  {
    title: 'Multi-Tenant SaaS',
    body: 'Organizations, Projects, and Submissions with role-based access control',
    icon: Building2,
    span: 'md:col-span-5',
    face: 'bg-tan text-plate-foreground [--lip-color:var(--tan-deep)]',
  },
  {
    title: 'CAD & Document Analysis',
    body: 'Support for IFC, DXF, PDF, DOCX with intelligent extraction',
    icon: ScanSearch,
    span: 'md:col-span-7',
    face: 'bg-card text-card-foreground',
  },
  {
    title: 'AI-Powered Validation',
    body: 'RAG + rules engine with local LLMs for compliance checking',
    icon: FileSearch,
    span: 'md:col-span-7',
    face: 'bg-primary-deep text-primary-foreground [--lip-color:var(--primary-lip)]',
  },
  {
    title: 'Human-in-the-Loop',
    body: 'Review workflow with feedback learning for continuous improvement',
    icon: Users,
    span: 'md:col-span-5',
    face: 'bg-card text-card-foreground',
  },
  {
    title: 'Compliance Reports',
    body: 'PDF reports with citations, evidence, and detailed findings',
    icon: FileText,
    span: 'md:col-span-4',
    face: 'bg-card text-card-foreground',
  },
  {
    title: 'Enterprise Security',
    body: 'RBAC, audit logs, secure file handling, and data isolation',
    icon: ShieldCheck,
    span: 'md:col-span-8',
    face: 'bg-brown text-brown-foreground [--lip-color:var(--edge)] dark:[--lip-color:var(--input)]',
  },
]

export default function Home() {
  return (
    <div className="flex min-h-screen flex-col">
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
        {/* Hero: copy on the left, the pipeline built as a stack on the right */}
        <section className="container px-4 pb-16 pt-12 sm:px-8 md:pt-20 lg:pb-24">
          <div className="grid items-end gap-14 lg:grid-cols-[1.05fr_1fr] lg:gap-10">
            <div className="assemble max-w-xl">
              <p className="mb-6 inline-flex items-center gap-2 rounded-[3px] border border-tan-deep bg-secondary px-2.5 py-1 text-xs font-bold uppercase tracking-[0.12em] text-secondary-foreground">
                <span className="h-2 w-2 rounded-full bg-plate" aria-hidden="true" />
                AI-Powered Building Compliance Platform
              </p>
              <h1 className="font-display text-[2.6rem] font-extrabold leading-[1.02] tracking-tight sm:text-6xl lg:text-[4.25rem]">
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
                  <LoadingLink href="#features">Learn More</LoadingLink>
                </Button>
              </div>
              <p className="mt-6 text-sm text-muted-foreground">
                14-day free trial · No credit card required · Cancel anytime
              </p>
            </div>

            {/* The stack */}
            <div className="mx-auto w-full max-w-lg lg:mx-0 lg:justify-self-end">
              <ol className="assemble flex flex-col-reverse gap-[9px]">
                {pipeline.map(({ step, title, detail, icon: Icon, face, shift, studs }) => (
                  <li
                    key={step}
                    className={`brick brick-thick studs relative flex items-center gap-3 rounded-md px-4 py-3.5 ${face} ${shift}`}
                    style={{ ['--stud-count' as string]: studs, ['--stud-inset' as string]: '18px' }}
                  >
                    <span className="font-display text-sm font-bold tabular opacity-60">{step}</span>
                    <Icon className="h-5 w-5 shrink-0" aria-hidden="true" />
                    <span className="min-w-0">
                      <span className="block font-display text-base font-bold leading-tight">{title}</span>
                      <span className="block text-xs font-medium opacity-75">{detail}</span>
                    </span>
                  </li>
                ))}
              </ol>
              {/* the orange plate everything sits on */}
              <div
                className="baseplate-strong mt-[9px] h-7 rounded-md border border-plate-deep bg-plate shadow-[inset_0_1px_0_0_hsl(0_0%_100%/0.4),0_5px_0_0_hsl(var(--plate-deep))]"
                aria-hidden="true"
              />
            </div>
          </div>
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

        {/* Features: a wall */}
        <section id="features" className="container scroll-mt-20 px-4 py-20 sm:px-8 lg:py-28">
          <div className="mb-10 flex flex-col gap-3 md:flex-row md:items-end md:justify-between">
            <h2 className="font-display text-3xl font-extrabold tracking-tight lg:text-5xl">
              Powerful Features
            </h2>
            <p className="max-w-md text-base text-muted-foreground md:text-right">
              Everything you need to streamline building compliance validation
            </p>
          </div>
          <div className="grid gap-x-[5px] gap-y-[10px] md:grid-cols-12">
            {features.map(({ title, body, icon: Icon, span, face }, i) => (
              <article
                key={title}
                className={`brick brick-thick relative flex gap-4 rounded-md p-6 lg:p-7 ${face} ${span} ${
                  i < 2 ? 'studs [--stud-count:5] [--stud-inset:20px]' : ''
                }`}
              >
                <Icon className="mt-1 h-6 w-6 shrink-0 opacity-80" aria-hidden="true" />
                <div>
                  <h3 className="mb-1.5 font-display text-xl font-bold leading-tight">{title}</h3>
                  <p className="text-sm leading-relaxed opacity-80">{body}</p>
                </div>
              </article>
            ))}
          </div>
        </section>
      </main>

      {/* Footer */}
      <footer className="border-t border-plate-deep bg-plate py-6 text-plate-foreground">
        <div className="container flex flex-col items-center justify-between gap-2 px-4 text-sm font-medium sm:flex-row sm:px-8">
          <Logo width={24} height={24} showText={false} tone="plate" />
          <p>&copy; {new Date().getFullYear()} CADVisor. All rights reserved.</p>
        </div>
      </footer>
    </div>
  )
}
