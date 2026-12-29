/** Ask again about every job that has not ended, until all have. */
import { announce } from './announce.svelte';
import { send } from './api/client';
import type { HistoryJob, Job } from './api/types';
import { isEnded, STATUS } from './jobs';

const EVERY_MS = 1000;

export function pollJobs(
  read: () => HistoryJob[],
  write: (change: (jobs: HistoryJob[]) => HistoryJob[]) => void
): void {
  const waiting = $derived(
    read()
      .filter((job) => !isEnded(job.status))
      .map((job) => job.job_id)
      .join(' ')
  );
  $effect(() => {
    if (!waiting) return;
    const ids = waiting.split(' ');
    let timer: ReturnType<typeof setTimeout>;
    let stopped = false;
    async function tick() {
      for (const id of ids) {
        const reply = await send<Job>('GET', `/v1/jobs/${id}`);
        if (stopped) return;
        if (reply.ok) {
          const now = reply.data;
          if (isEnded(now.status)) announce(`Job ${STATUS[now.status].label.toLowerCase()}`);
          write((jobs) => jobs.map((job) => (job.job_id === id ? { ...job, ...now } : job)));
        } else if (reply.status === 404) {
          write((jobs) => jobs.filter((job) => job.job_id !== id));
        }
      }
      if (!stopped) timer = setTimeout(tick, EVERY_MS);
    }
    timer = setTimeout(tick, EVERY_MS);
    return () => {
      stopped = true;
      clearTimeout(timer);
    };
  });
}
