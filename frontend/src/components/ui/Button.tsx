import type { AnchorHTMLAttributes, ButtonHTMLAttributes, ReactNode } from 'react';
import { Link } from 'react-router';

export type ButtonVariant = 'solid' | 'outline';

/** Square 46px-high button style shared by every call to action. */
export function buttonClass(variant: ButtonVariant = 'solid', extra = '') {
  const base = 'inline-flex min-h-[46px] items-center gap-2.5 border border-ink px-5 text-sm no-underline transition-colors';
  const look = variant === 'solid' ? 'bg-ink text-paper hover:bg-ink-2' : 'hover:bg-ink hover:text-paper';
  return `${base} ${look}${extra ? ` ${extra}` : ''}`;
}

type Common = { variant?: ButtonVariant; className?: string; children: ReactNode };

export function Button({ variant, className, children, type = 'button', ...rest }: Common & ButtonHTMLAttributes<HTMLButtonElement>) {
  return (
    <button type={type} className={buttonClass(variant, className)} {...rest}>
      {children}
    </button>
  );
}

/** In-app route (react-router Link). */
export function ButtonLink({ variant, className, children, to }: Common & { to: string }) {
  return (
    <Link to={to} className={buttonClass(variant, className)}>
      {children}
    </Link>
  );
}

/** Same-page anchor (e.g. "#repeat"). */
export function ButtonAnchor({ variant, className, children, ...rest }: Common & AnchorHTMLAttributes<HTMLAnchorElement>) {
  return (
    <a className={buttonClass(variant, className)} {...rest}>
      {children}
    </a>
  );
}
