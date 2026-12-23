import type { Job } from './api';
import { jobWords } from './mood';
import type { useJobs } from './useJobs';

/** Long work that goes on, and what is done but not yet seen. */
export function Jobs({ work, onOpen }: { work: ReturnType<typeof useJobs>; onOpen: (job: Job) => void }) {
  if (!work.jobs.length && !work.problem) return null;
  return (
    <section className="jobs" aria-label="Jobb i bakgrunden">
      <p className="problem" role="alert">
        {work.problem}
      </p>
      <ul>
        {work.jobs.map((job) => (
          <li key={job.id} className={job.state}>
            <span className="grow">
              {job.title}
              <small className={job.state === 'error' ? 'problem' : 'muted'}>{jobWords(job)}</small>
              {job.state === 'running' && job.total > 0 && <progress value={job.done} max={job.total} aria-label="Förlopp" />}
            </span>
            {job.state === 'done' && (
              <button type="button" className="primary" onClick={() => onOpen(job)}>
                Visa
              </button>
            )}
            {job.state === 'error' && (
              <button type="button" onClick={() => void work.retry(job.id)}>
                Försök igen
              </button>
            )}
            <button
              type="button"
              className={job.state === 'done' || job.state === 'error' ? 'icon' : ''}
              onClick={() => void work.remove(job.id)}
              aria-label={job.state === 'done' ? `Dölj ${job.title}` : `Stoppa ${job.title}`}
            >
              {job.state === 'done' || job.state === 'error' ? '✕' : 'Stoppa'}
            </button>
          </li>
        ))}
      </ul>
    </section>
  );
}
