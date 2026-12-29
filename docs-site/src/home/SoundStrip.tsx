import {useEffect, useRef, useState, type ReactNode} from 'react';
import useBaseUrl from '@docusaurus/useBaseUrl';

import sounds from './sounds.json';
import styles from './SoundStrip.module.css';

/**
 * The hero's picture: a sentence above the sound it became. The files in static/audio were made by the
 * app; sounds.json has their peaks and what the app recorded about them. A word stands where it is
 * heard.
 */
const BAR = 4;
const HEIGHT = 100;

function Wave({peaks, className}: {peaks: number[]; className: string}): ReactNode {
  return (
    <svg className={className} viewBox={`0 0 ${peaks.length * BAR} ${HEIGHT}`} preserveAspectRatio="none" aria-hidden="true">
      {peaks.map((peak, index) => {
        const height = Math.max(1.5, peak * HEIGHT);
        return <rect key={index} x={index * BAR} y={(HEIGHT - height) / 2} width={BAR * 0.6} height={height} />;
      })}
    </svg>
  );
}

export default function SoundStrip(): ReactNode {
  const [chosen, setChosen] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [at, setAt] = useState(0);
  const audio = useRef<HTMLAudioElement>(null);
  const sound = sounds[chosen];
  const source = useBaseUrl(sound.file);

  // The browser reports the time four times a second; the line should move evenly.
  useEffect(() => {
    if (!playing) return undefined;
    let frame = 0;
    const step = () => {
      const now = audio.current;
      if (now?.duration) setAt(now.currentTime / now.duration);
      frame = requestAnimationFrame(step);
    };
    frame = requestAnimationFrame(step);
    return () => cancelAnimationFrame(frame);
  }, [playing]);

  function choose(index: number) {
    audio.current?.pause();
    setChosen(index);
    setAt(0);
  }

  function toggle() {
    if (playing) audio.current?.pause();
    else audio.current?.play().catch(() => setPlaying(false));
  }

  function seek(to: number) {
    setAt(to);
    if (audio.current) audio.current.currentTime = to * (audio.current.duration || sound.made.seconds);
  }

  return (
    <div className={styles.strip}>
      <div className={styles.choices} role="group" aria-label="Sounds to listen to">
        {sounds.map((one, index) => (
          <button key={one.file} type="button" aria-pressed={index === chosen} onClick={() => choose(index)}>
            {one.name}
          </button>
        ))}
      </div>

      <p className={styles.words} aria-label={sound.words.map((word) => word.text).join(' ')}>
        {sound.words.map((word, index) => (
          <span
            key={word.text}
            className={at > 0 && at >= word.at && at < (sound.words[index + 1]?.at ?? 1.01) ? styles.heard : undefined}
            style={{'--at': `${word.at * 100}%`} as React.CSSProperties}>
            {word.text}
          </span>
        ))}
      </p>

      <div className={styles.wave}>
        <Wave peaks={sound.peaks} className={styles.all} />
        <div className={styles.played} style={{clipPath: `inset(0 ${100 - at * 100}% 0 0)`}}>
          <Wave peaks={sound.peaks} className={styles.all} />
        </div>
        <input
          type="range"
          min={0}
          max={1}
          step={0.01}
          value={at}
          aria-label="Position in the sound"
          onChange={(event) => seek(Number(event.currentTarget.value))}
        />
      </div>

      <div className={styles.label}>
        <button type="button" className={styles.play} onClick={toggle}>
          <svg viewBox="0 0 16 16" aria-hidden="true">
            {playing ? <path d="M3 2h4v12H3zM9 2h4v12H9z" /> : <path d="M3 1.5v13l11-6.5z" />}
          </svg>
          {playing ? 'Pause' : 'Play'}
        </button>
        <dl>
          {[
            ['Model', sound.made.model],
            ['Revision', sound.made.revision],
            ['Licence', sound.made.licence],
            ['Seed', sound.made.seed],
            ['Measured', `${sound.made.seconds} s, ${sound.made.lufs} LUFS`],
          ].map(([name, value]) => (
            <div key={name}>
              <dt>{name}</dt>
              <dd>{value}</dd>
            </div>
          ))}
        </dl>
      </div>
      <audio
        ref={audio}
        src={source}
        preload="none"
        onPlay={() => setPlaying(true)}
        onPause={() => setPlaying(false)}
        onEnded={() => setAt(0)}
      />
    </div>
  );
}
