import type { ReactNode } from 'react';
import { Link } from 'react-router';

/** Underlined sage text link (in-app route). Size and layout come from `className`. */
export function TextLink({ to, className = '', children }: { to: string; className?: string; children: ReactNode }) {
  return (
    <Link to={to} className={`border-b border-sage text-sage-ink no-underline${className ? ` ${className}` : ''}`}>
      {children}
    </Link>
  );
}
