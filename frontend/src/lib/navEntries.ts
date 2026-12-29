// Provenance: copied from OpenAudio's frontend/src/lib/navEntries.ts; the entries are this app's.
import type { IconName } from './components/ui/iconRegistry';

type Href = '/' | '/history' | '/library' | '/models' | '/settings';

interface NavGroup {
  label: string;
  items: { href: Href; label: string; icon: IconName }[];
}

export const NAV: NavGroup[] = [
  {
    label: 'Sounds',
    items: [
      { href: '/', label: 'Make', icon: 'audio-lines' },
      { href: '/history', label: 'History', icon: 'history' },
      { href: '/library', label: 'Library', icon: 'library' }
    ]
  },
  {
    label: 'System',
    items: [
      { href: '/models', label: 'Models', icon: 'boxes' },
      { href: '/settings', label: 'Settings', icon: 'settings' }
    ]
  }
];

/** The nav entry a path belongs to. */
export function currentEntry(pathname: string): Href | '' {
  return (
    NAV.flatMap((group) => group.items).find(
      (item) => pathname === item.href || pathname.startsWith(`${item.href}/`)
    )?.href ?? ''
  );
}
