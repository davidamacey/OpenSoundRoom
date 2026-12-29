const UNITS = ['B', 'KB', 'MB', 'GB', 'TB'];

export function formatBytes(bytes: number): string {
  const power = bytes < 1 ? 0 : Math.min(Math.floor(Math.log10(bytes) / 3), UNITS.length - 1);
  return `${+(bytes / 1000 ** power).toFixed(1)} ${UNITS[power]}`;
}

/** `8 s`, `3 min 5 s`. */
export function formatSeconds(seconds: number): string {
  const whole = +seconds.toFixed(1);
  if (whole < 60) return `${whole} s`;
  const rounded = Math.round(whole);
  return `${Math.floor(rounded / 60)} min ${rounded % 60} s`;
}

/** The server renders in UTC and says so, so that the page does not jump when it takes over. */
export function formatTime(iso: string): string {
  return `${iso.slice(0, 10)} ${iso.slice(11, 16)} UTC`;
}
