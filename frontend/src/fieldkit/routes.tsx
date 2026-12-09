import type { RouteObject } from 'react-router';

import { SweepPage } from './sweep/SweepPage';

/** FieldKit's pages, inside UNDM's app shell (FIELDKIT.md). */
export const fieldkitRoutes: RouteObject[] = [
  { path: 'fieldkit/sweep', element: <SweepPage /> },
  { path: 'fieldkit/sweep/:sweepId', element: <SweepPage /> },
];
