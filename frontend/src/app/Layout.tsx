import { useEffect, useRef, useState } from 'react';
import { Link, NavLink, Outlet, useLocation } from 'react-router';
import { SvgDefs } from '../components/PackageGraphic';
import { useDataState } from '../data/DataContext';
import { PAGE_NAMES } from '../lib/models';

const NAV = [
  { to: '/', label: PAGE_NAMES.home },
  { to: '/playground', label: PAGE_NAMES.playground },
  { to: '/compare', label: PAGE_NAMES.compare },
  { to: '/about', label: PAGE_NAMES.about },
];

function SyntheticNotice() {
  const { state } = useDataState();
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => e.key === 'Escape' && setOpen(false);
    const onClick = (e: MouseEvent) => ref.current && !ref.current.contains(e.target as Node) && setOpen(false);
    document.addEventListener('keydown', onKey);
    document.addEventListener('mousedown', onClick);
    return () => {
      document.removeEventListener('keydown', onKey);
      document.removeEventListener('mousedown', onClick);
    };
  }, [open]);
  const d = state.status === 'ready' ? state.data : null;
  return (
    <div ref={ref} className="relative">
      <button
        type="button"
        aria-expanded={open}
        aria-controls="synthetic-notice"
        onClick={() => setOpen((v) => !v)}
        className="whitespace-nowrap border border-line px-2.5 py-1.5 text-xs text-muted transition-colors hover:border-muted hover:text-ink"
      >
        합성 데이터 데모
      </button>
      {open && (
        <div
          id="synthetic-notice"
          className="absolute right-0 top-[calc(100%+10px)] z-30 flex w-[min(360px,calc(100vw-32px))] flex-col gap-2 border border-ink bg-raised px-5 py-4 text-small text-ink-2"
        >
          <b className="font-medium text-ink">합성 데이터 데모</b>
          <span>이 사이트의 고객·상품·주문은 규칙으로 만든 합성 데이터입니다. 화면의 결과는 실제 추천 성능이 아닙니다.</span>
          {d && <span>{d.customerNote}</span>}
          {d && <span>{d.scoreNote}</span>}
          {d && <span className="text-muted">데이터 확인일 {d.manifest.created_at.slice(0, 10)}</span>}
        </div>
      )}
    </div>
  );
}

function Footer() {
  const { state } = useDataState();
  const d = state.status === 'ready' ? state.data : null;
  return (
    <footer className="wrap">
      <div className="flex flex-wrap justify-between gap-x-8 gap-y-3 border-t border-line pb-12 pt-6 text-xs text-muted">
        <p className="m-0 max-w-text">
          {d ? `${d.customerNote} ${d.metricsNotes[0] ?? ''} ` : ''}
          이 사이트의 고객·상품·주문은 규칙으로 만든 합성 데이터입니다.
        </p>
        {d && (
          <p className="m-0" data-testid="footer-versions" data-dataset-version={d.manifest.dataset_version} data-model-versions={Object.values(d.manifest.models).map((m) => m.model_version).join(' ')}>
            데이터 확인일 {d.manifest.created_at.slice(0, 10)}
          </p>
        )}
      </div>
    </footer>
  );
}

export function Layout() {
  const { pathname } = useLocation();
  // block body on purpose: newer browsers return a Promise from scrollTo, and an effect must return
  // nothing or a cleanup function (returning the Promise crashed React on route changes)
  useEffect(() => {
    window.scrollTo(0, 0);
  }, [pathname]);
  return (
    <>
      <SvgDefs />
      <a href="#main" className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-50 focus:bg-ink focus:px-4 focus:py-2 focus:text-paper">
        본문으로 건너뛰기
      </a>
      <header className="sticky top-0 z-20 border-b border-ink bg-paper/95 backdrop-blur-sm">
        <div className="wrap flex h-16 items-center justify-between gap-6">
          <Link to="/" className="whitespace-nowrap font-latin text-logo tracking-[-0.01em] no-underline sm:text-logo-lg">
            Your Next Basket
          </Link>
          <nav aria-label="주 메뉴" className="hidden gap-7 text-sm md:flex">
            {NAV.map((n) => (
              <NavLink
                key={n.to}
                to={n.to}
                end
                className={({ isActive }) => `border-b py-1.5 no-underline ${isActive ? 'border-ink' : 'border-transparent hover:border-line'}`}
              >
                {n.label}
              </NavLink>
            ))}
          </nav>
          <SyntheticNotice />
        </div>
        <nav aria-label="주 메뉴 (모바일)" className="wrap flex gap-5 overflow-x-auto border-t border-line text-small md:hidden">
          {NAV.map((n) => (
            <NavLink
              key={n.to}
              to={n.to}
              end
              className={({ isActive }) => `whitespace-nowrap border-b-2 py-2.5 no-underline ${isActive ? 'border-ink text-ink' : 'border-transparent text-muted'}`}
            >
              {n.label}
            </NavLink>
          ))}
        </nav>
      </header>
      <main id="main">
        <Outlet />
      </main>
      <Footer />
    </>
  );
}
