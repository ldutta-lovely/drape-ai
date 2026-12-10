import { useRef, type ReactNode } from 'react';
import { useInView, usePrefersReducedMotion } from '../lib/useScrollMotion';

interface ScrollRevealSectionProps {
  children: ReactNode;
  delayMs?: number;
  className?: string;
}

export function ScrollRevealSection({ children, delayMs = 0, className = '' }: ScrollRevealSectionProps) {
  const ref = useRef<HTMLDivElement | null>(null);
  const inView = useInView(ref, 0.12);
  const reduced = usePrefersReducedMotion();

  const style = reduced
    ? undefined
    : {
        opacity: inView ? 1 : 0,
        transform: inView ? 'translateY(0px)' : 'translateY(12px)',
        transition: `opacity 520ms cubic-bezier(0.33, 1, 0.68, 1) ${delayMs}ms, transform 520ms cubic-bezier(0.33, 1, 0.68, 1) ${delayMs}ms`,
      };

  return (
    <div ref={ref} style={style} className={className}>
      {children}
    </div>
  );
}
