import { MotionConfig } from 'motion/react';
import { createBrowserRouter, RouterProvider } from 'react-router';
import { DataProvider } from '../data/DataContext';
import About from '../pages/About';
import Compare from '../pages/Compare';
import Home from '../pages/Home';
import NotFound from '../pages/NotFound';
import Playground from '../pages/Playground';
import { Layout } from './Layout';

export const routes = [
  {
    path: '/',
    element: <Layout />,
    children: [
      { index: true, element: <Home /> },
      { path: 'playground', element: <Playground /> },
      { path: 'compare', element: <Compare /> },
      { path: 'about', element: <About /> },
      { path: '*', element: <NotFound /> },
    ],
  },
];

const router = createBrowserRouter(routes);

export function App() {
  return (
    // reducedMotion="user": with prefers-reduced-motion, Motion skips transform/layout animations
    <MotionConfig reducedMotion="user">
      <DataProvider>
        <RouterProvider router={router} />
      </DataProvider>
    </MotionConfig>
  );
}
