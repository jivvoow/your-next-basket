import { LazyMotion, MotionConfig } from 'motion/react';
import { lazy, Suspense, useEffect, type ComponentType, type LazyExoticComponent } from 'react';
import { createBrowserRouter, RouterProvider } from 'react-router';
import { LoadingScreen } from '../components/StatusScreens';
import { DataProvider } from '../data/DataContext';
import Home from '../pages/Home';
import { Layout } from './Layout';

// Code splitting (performance pass): Home is in the entry chunk; the other pages are separate chunks,
// fetched in the background once the first screen is idle so navigation does not wait for them.
const pageImports = {
  playground: () => import('../pages/Playground'),
  compare: () => import('../pages/Compare'),
  about: () => import('../pages/About'),
  notFound: () => import('../pages/NotFound'),
};
const Playground = lazy(pageImports.playground);
const Compare = lazy(pageImports.compare);
const About = lazy(pageImports.about);
const NotFound = lazy(pageImports.notFound);

const page = (P: LazyExoticComponent<ComponentType>) => (
  <Suspense fallback={<LoadingScreen />}>
    <P />
  </Suspense>
);

export const routes = [
  {
    path: '/',
    element: <Layout />,
    children: [
      { index: true, element: <Home /> },
      { path: 'playground', element: page(Playground) },
      { path: 'compare', element: page(Compare) },
      { path: 'about', element: page(About) },
      { path: '*', element: page(NotFound) },
    ],
  },
];

/** Warm the page chunks after the first screen: idle callback (or a short timeout where unsupported). */
export function prefetchPages(): () => void {
  const run = () => Object.values(pageImports).forEach((f) => void f().catch(() => {}));
  const w = window as Window & { requestIdleCallback?: (cb: () => void, o?: { timeout: number }) => number; cancelIdleCallback?: (id: number) => void };
  if (w.requestIdleCallback) {
    const id = w.requestIdleCallback(run, { timeout: 4000 });
    return () => w.cancelIdleCallback?.(id);
  }
  const t = setTimeout(run, 1500);
  return () => clearTimeout(t);
}

const loadMotionFeatures = () => import('../design/motionFeatures').then((r) => r.default);

const router = createBrowserRouter(routes);

export function App() {
  useEffect(() => {
    const start = () => prefetchPages();
    if (document.readyState === 'complete') return start();
    let cancel = () => {};
    const onLoad = () => (cancel = start());
    window.addEventListener('load', onLoad, { once: true });
    return () => {
      window.removeEventListener('load', onLoad);
      cancel();
    };
  }, []);
  return (
    // reducedMotion="user": with prefers-reduced-motion, Motion skips transform/layout animations
    <MotionConfig reducedMotion="user">
      {/* strict: every animated element uses `m.*`, so the feature code stays out of the entry chunk */}
      <LazyMotion features={loadMotionFeatures} strict>
        <DataProvider>
          <RouterProvider router={router} />
        </DataProvider>
      </LazyMotion>
    </MotionConfig>
  );
}
