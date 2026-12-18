import type { ReactNode } from 'react'

export function Card({
  children,
  className = '',
}: {
  children: ReactNode
  className?: string
}) {
  return (
    <div className={`rounded-lg border border-line bg-surface ${className}`}>
      {children}
    </div>
  )
}

export function CategoryDot({ color, size = 10 }: { color: string; size?: number }) {
  return (
    <span
      className="inline-block shrink-0 rounded-full"
      style={{ backgroundColor: color, width: size, height: size }}
    />
  )
}

export function CategoryBadge({
  color,
  icon,
  name,
}: {
  color: string
  icon: string
  name: string
}) {
  return (
    <span className="inline-flex items-center gap-2 whitespace-nowrap text-sm">
      <CategoryDot color={color} />
      <span>
        {icon} {name}
      </span>
    </span>
  )
}

/** Title row of a view: quiet label on the left, actions on the right. */
export function PageHeader({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div className="flex flex-wrap items-center justify-between gap-3">
      <h2 className="page-title">{title}</h2>
      {children && <div className="flex items-center gap-3">{children}</div>}
    </div>
  )
}

/**
 * Inline status message.
 *
 * Errors, confirmations and caveats all read the same way — a tinted band under
 * the thing they refer to — so they share one component rather than repeating
 * the same six utility classes at every call site.
 */
export function Notice({
  tone = 'info',
  className = '',
  children,
}: {
  tone?: 'error' | 'success' | 'info'
  className?: string
  children: ReactNode
}) {
  const styles =
    tone === 'error'
      ? 'bg-negative/10 text-negative'
      : tone === 'success'
        ? 'bg-positive/10 text-positive'
        : 'bg-surface2 text-muted'
  return <p className={`rounded-md px-3 py-2 text-sm ${styles} ${className}`}>{children}</p>
}

export function EmptyState({
  title,
  hint,
  action,
}: {
  title: string
  hint?: string
  action?: ReactNode
}) {
  return (
    <div className="flex flex-col items-center justify-center gap-3 rounded-lg border border-dashed border-line px-6 py-16 text-center">
      <p className="text-lg font-semibold text-fg">{title}</p>
      {hint && <p className="max-w-md text-sm text-muted">{hint}</p>}
      {action}
    </div>
  )
}

/** Primary action button (inverted), or a bordered secondary. */
export function Button({
  children,
  onClick,
  type = 'button',
  disabled,
  variant = 'primary',
  className = '',
}: {
  children: ReactNode
  onClick?: () => void
  type?: 'button' | 'submit'
  disabled?: boolean
  variant?: 'primary' | 'secondary'
  className?: string
}) {
  const base =
    'inline-flex items-center justify-center gap-2 rounded-md px-3.5 py-2 text-sm font-medium transition disabled:opacity-60'
  const styles =
    variant === 'primary'
      ? 'btn-primary'
      : 'border border-line text-fg hover:bg-surface2'
  return (
    <button type={type} onClick={onClick} disabled={disabled} className={`${base} ${styles} ${className}`}>
      {children}
    </button>
  )
}

/**
 * Standard form control styling.
 *
 * Deliberately carries no width: a filter dropdown should be as wide as its
 * longest option, a form field as wide as its column. Add `w-full` where the
 * control is meant to fill — appending it here instead left every select
 * stretched across the page, since `w-auto` does not reliably win against a
 * `w-full` baked into the shared string.
 */
export const inputCls =
  'rounded-md border border-line bg-surface2 px-3 py-2 text-sm text-fg placeholder:text-faint focus:outline-none focus:ring-2 focus:ring-fg/15'
