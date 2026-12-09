import { IconBarcode } from '@tabler/icons-react';

import type { NavGroup } from '../components/nav';
import { fkPaths } from './paths';

/** FieldKit's own group in the sidebar, after UNDM's Work group (FIELDKIT.md). */
export const FIELDKIT_GROUP: NavGroup = {
  label: 'FieldKit',
  items: [
    { to: fkPaths.sweep, label: 'Serial-number sweep', icon: IconBarcode },
  ],
};
