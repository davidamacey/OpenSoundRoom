// Provenance: the pattern is OpenAudio's frontend/src/lib/components/ui/iconRegistry.ts.
/** Lucide icons (ISC), one deep import each so the bundle holds only these. */
import type { LucideIcon } from '@lucide/svelte';
import AudioLines from '@lucide/svelte/icons/audio-lines';
import Boxes from '@lucide/svelte/icons/boxes';
import Download from '@lucide/svelte/icons/download';
import History from '@lucide/svelte/icons/history';
import Library from '@lucide/svelte/icons/library';
import Settings from '@lucide/svelte/icons/settings';
import SquareDashed from '@lucide/svelte/icons/square-dashed';
import TriangleAlert from '@lucide/svelte/icons/triangle-alert';
import X from '@lucide/svelte/icons/x';

export const ICONS = {
  'audio-lines': AudioLines,
  boxes: Boxes,
  download: Download,
  history: History,
  library: Library,
  settings: Settings,
  'square-dashed': SquareDashed,
  'triangle-alert': TriangleAlert,
  x: X
} satisfies Record<string, LucideIcon>;

export type IconName = keyof typeof ICONS;
