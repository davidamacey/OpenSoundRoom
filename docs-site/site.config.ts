/**
 * Single site-identity module, as in the other Open* docs sites (OpenAudio, OpenSpeakers,
 * OpenCutRoom): the names and addresses live here, the home page's words in
 * `src/home/content.tsx`. No client-only code, so both docusaurus.config.ts and components import it.
 */

export type SiteLink = {label: string; to?: string; href?: string};
export type SiteLinkGroup = {title: string; items: SiteLink[]};

const githubRepo = 'https://github.com/davidamacey/OpenSoundRoom';

export const siteConfig = {
  title: 'OpenSoundRoom',
  tagline: 'Music and sound effects made on your own graphics card, each file with the model and licence it came from',
  favicon: 'img/favicon.svg',
  logo: 'img/logo.svg',

  // GitHub Pages deployment target.
  organizationName: new URL(githubRepo).pathname.split('/')[1],
  projectName: 'OpenSoundRoom',
  url: 'https://davidamacey.github.io',
  baseUrl: '/OpenSoundRoom/',

  githubRepo,
  editUrlBase: `${githubRepo}/tree/main/docs-site/`,

  license: 'AGPL-3.0-or-later',
  copyrightHolder: 'OpenSoundRoom contributors',

  announcementBar: {
    id: 'release-0-1-0',
    content: 'OpenSoundRoom 0.1.0 is out, with images on Docker Hub.',
    backgroundColor: '#0c211d',
    textColor: '#b4cdc2',
  },

  navbar: {
    title: 'OpenSoundRoom',
    items: [
      {to: '/docs/intro', position: 'left' as const, label: 'Docs'},
      {to: '/docs/using/web-page', position: 'left' as const, label: 'Using it'},
      {to: '/docs/reference/api', position: 'left' as const, label: 'API'},
      {href: githubRepo, position: 'right' as const, label: 'GitHub'},
    ],
  },

  footerLinkGroups: [
    {
      title: 'Documentation',
      items: [
        {label: 'Install', to: '/docs/getting-started/install'},
        {label: 'Your first sound', to: '/docs/getting-started/first-sound'},
        {label: 'Troubleshooting', to: '/docs/operations/troubleshooting'},
        {label: 'Configuration', to: '/docs/reference/configuration'},
        {label: 'API reference', to: '/docs/reference/api'},
      ],
    },
    {
      title: 'Project',
      items: [
        {label: 'GitHub', href: githubRepo},
        {label: 'Docker Hub', href: 'https://hub.docker.com/r/davidamacey/opensoundroom-api'},
        {label: 'Changelog', href: `${githubRepo}/blob/main/CHANGELOG.md`},
        {label: 'Report a problem', href: `${githubRepo}/issues`},
        {label: 'Contributing', to: '/docs/development/contributing'},
      ],
    },
    {
      title: 'Related projects',
      items: [
        {label: 'OpenTranscribe', href: 'https://docs.opentranscribe.app'},
        {label: 'OpenProcessor', href: 'https://davidamacey.github.io/OpenProcessor/'},
        {label: 'OpenAudio', href: 'https://davidamacey.github.io/OpenAudio/'},
        {label: 'OpenPapers', href: 'https://davidamacey.github.io/OpenPapers/'},
        {label: 'OpenUpscale', href: 'https://davidamacey.github.io/OpenUpscale/'},
      ],
    },
  ] satisfies SiteLinkGroup[],
};

export type SiteConfig = typeof siteConfig;
