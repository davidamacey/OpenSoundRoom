// Provenance: the shape of OpenPapers' docs-site/sidebars.ts (commit 18bf766).
import type {SidebarsConfig} from '@docusaurus/plugin-content-docs';

const category = (label: string, items: string[]) => ({type: 'category' as const, label, items});

const sidebars: SidebarsConfig = {
  docsSidebar: [
    'intro',
    category('Getting started', ['getting-started/install', 'getting-started/first-sound']),
    category('Using', ['using/web-page', 'using/jobs']),
    category('Operations', [
      'operations/models',
      'operations/backup-restore',
      'operations/suite',
      'operations/troubleshooting',
    ]),
    category('Architecture', ['architecture/overview', 'architecture/security']),
    category('Development', [
      'development/contributing',
      'development/testing',
      'development/contract',
      'development/releasing',
    ]),
    category('Reference', ['reference/configuration', 'reference/api']),
  ],
};

export default sidebars;
