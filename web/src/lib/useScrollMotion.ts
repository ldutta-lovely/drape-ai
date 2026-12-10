import { useEffect, useState, type RefObject } from 'react';

export function usePrefersReducedMotion(): boolean {
  const [reduced, setReduced] = useState<boolean>(() => {
    if (typeof window === 'undefined' || typeof window.matchMedia !== 'function') {
      return false;
    }
    return window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  });

  useEffect(() => {
    if (typeof window === 'undefined' || typeof window.matchMedia !== 'function') return;
    const mq = window.matchMedia('(prefers-reduced-motion: reduce)');
    setReduced(mq.matches);
    const onChange = (event: MediaQueryListEvent) => setReduced(event.matches);
    mq.addEventListener('change', onChange);
    return () => mq.removeEventListener('change', onChange);
  }, []);

  return reduced;
}

/** Continuous 0..1 collapse ratio based on window scrollY (reverses smoothly on scroll up). */
export function useWindowScrollCollapse(thresholdPx = 210): number {
  const reduced = usePrefersReducedMotion();
  const [progress, setProgress] = useState(0);

  useEffect(() => {
    if (typeof window === 'undefined' || reduced) {
      setProgress(0);
      return;
    }

    let rafId = 0;
    const update = () => {
      rafId = 0;
      const next = Math.min(1, Math.max(0, window.scrollY / Math.max(1, thresholdPx)));
      setProgress(next);
    };
    const onScroll = () => {
      if (!rafId) {
        rafId = window.requestAnimationFrame(update);
      }
    };

    update();
    window.addEventListener('scroll', onScroll, { passive: true });
    window.addEventListener('resize', onScroll, { passive: true });
    return () => {
      if (rafId) window.cancelAnimationFrame(rafId);
      window.removeEventListener('scroll', onScroll);
      window.removeEventListener('resize', onScroll);
    };
  }, [thresholdPx, reduced]);

  return progress;
}

/**
 * Continuous 0..1 progress as an element scrolls through the viewport.
 * At progress=0 the section top reaches the lower viewport; at progress=1
 * its scroll travel finishes near the upper viewport.
 */
export function useElementScrollProgress(ref: RefObject<HTMLElement | null>): number {
  const reduced = usePrefersReducedMotion();
  const [progress, setProgress] = useState(() => (reduced ? 1 : 0));

  useEffect(() => {
    if (typeof window === 'undefined') return;
    if (reduced) {
      setProgress(1);
      return;
    }

    let rafId = 0;
    const update = () => {
      rafId = 0;
      const el = ref.current;
      if (!el) return;
      const rect = el.getBoundingClientRect();
      const vh = window.innerHeight || 800;
      const totalTravel = rect.height + vh * 0.45;
      const traversed = vh * 0.85 - rect.top;
      const next = totalTravel > 0 ? Math.min(1, Math.max(0, traversed / totalTravel)) : 1;
      setProgress(next);
    };

    const onScroll = () => {
      if (!rafId) {
        rafId = window.requestAnimationFrame(update);
      }
    };

    update();
    window.addEventListener('scroll', onScroll, { passive: true });
    window.addEventListener('resize', onScroll, { passive: true });
    return () => {
      if (rafId) window.cancelAnimationFrame(rafId);
      window.removeEventListener('scroll', onScroll);
      window.removeEventListener('resize', onScroll);
    };
  }, [ref, reduced]);

  return progress;
}

/** IntersectionObserver visibility hook with safe fallback in headless/test environments. */
export function useInView(ref: RefObject<HTMLElement | null>, threshold = 0.2): boolean {
  const reduced = usePrefersReducedMotion();
  const hasObserver = typeof IntersectionObserver !== 'undefined';
  const [inView, setInView] = useState(() => reduced || !hasObserver);

  useEffect(() => {
    if (reduced || typeof IntersectionObserver === 'undefined') {
      setInView(true);
      return;
    }
    const el = ref.current;
    if (!el) return;

    const observer = new IntersectionObserver(
      (entries) => {
        for (const entry of entries) {
          if (entry.isIntersecting) {
            setInView(true);
          }
        }
      },
      { threshold },
    );
    observer.observe(el);
    return () => observer.disconnect();
  }, [ref, threshold, reduced]);

  return inView;
}

/** Smoothly interpolates 0 -> 1 with easeOutCubic when triggered (instant when reduced motion). */
export function useEaseOutReveal(triggered: boolean, durationMs = 580): number {
  const reduced = usePrefersReducedMotion();
  const [value, setValue] = useState(() => (triggered && reduced ? 1 : 0));

  useEffect(() => {
    if (!triggered) {
      setValue(0);
      return;
    }
    if (reduced || typeof window === 'undefined' || typeof window.requestAnimationFrame !== 'function') {
      setValue(1);
      return;
    }

    let rafId = 0;
    const start = performance.now();
    const tick = (now: number) => {
      const t = Math.min(1, Math.max(0, (now - start) / durationMs));
      const eased = 1 - Math.pow(1 - t, 3);
      setValue(eased);
      if (t < 1) {
        rafId = window.requestAnimationFrame(tick);
      }
    };
    rafId = window.requestAnimationFrame(tick);
    return () => {
      if (rafId) window.cancelAnimationFrame(rafId);
    };
  }, [triggered, durationMs, reduced]);

  return value;
}
