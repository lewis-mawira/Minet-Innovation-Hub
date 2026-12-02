import { useCallback, useEffect, useRef, useState } from 'react';
import { Captions, CaptionsOff, ChevronRight, Maximize, Minimize, Pause, Play,
         RectangleHorizontal, Settings, Volume2, VolumeX } from 'lucide-react';

export interface Chapter { title: string; start: number }

const SPEEDS = [0.75, 1, 1.25, 1.5, 2];
const AUTOPLAY_KEY = 'minet.video.autoplay';

function clock(seconds: number): string {
  const s = Math.max(0, Math.floor(seconds || 0));
  const h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60);
  const rest = String(s % 60).padStart(2, '0');
  return h ? `${h}:${String(m).padStart(2, '0')}:${rest}` : `${m}:${rest}`;
}

/** The learner's lesson video: dark player with a chaptered progress bar. */
export function VideoPlayer({ src, captions, chapters, duration: knownDuration, title, onEnded,
                              theater, onTheater }: {
  src: string; captions?: string; chapters?: Chapter[]; duration?: number; title: string;
  onEnded?: (autoplay: boolean) => void; theater?: boolean; onTheater?: () => void;
}) {
  const box = useRef<HTMLDivElement>(null);
  const video = useRef<HTMLVideoElement>(null);
  const [playing, setPlaying] = useState(false);
  const [time, setTime] = useState(0);
  const [duration, setDuration] = useState(knownDuration ?? 0);
  const [muted, setMuted] = useState(false);
  const [volume, setVolume] = useState(1);
  const [showCaptions, setShowCaptions] = useState(Boolean(captions));
  const [speed, setSpeed] = useState(1);
  const [menu, setMenu] = useState<'chapters' | 'settings' | null>(null);
  const [full, setFull] = useState(false);
  const [idle, setIdle] = useState(false);
  const [autoplay, setAutoplay] = useState(() => localStorage.getItem(AUTOPLAY_KEY) === 'true');
  const idleTimer = useRef<number>();

  const parts: Chapter[] = chapters?.length ? chapters : [{ title, start: 0 }];
  const total = duration || parts[parts.length - 1].start + 1;
  const current = [...parts].reverse().find((c) => time >= c.start - 0.05) ?? parts[0];

  const toggle = useCallback(() => {
    const v = video.current;
    if (!v) return;
    if (v.paused) void v.play().catch(() => undefined); else v.pause();
  }, []);
  const seek = useCallback((to: number) => {
    const v = video.current;
    if (v) { v.currentTime = Math.max(0, Math.min(to, v.duration || to)); setTime(v.currentTime); }
  }, []);

  useEffect(() => {
    const track = video.current?.textTracks[0];
    if (track) track.mode = showCaptions ? 'showing' : 'hidden';
  }, [showCaptions, src]);

  useEffect(() => {
    const changed = () => setFull(document.fullscreenElement === box.current);
    document.addEventListener('fullscreenchange', changed);
    return () => document.removeEventListener('fullscreenchange', changed);
  }, []);

  // Controls fade away while playing and return on any movement or focus.
  const wake = () => {
    setIdle(false);
    window.clearTimeout(idleTimer.current);
    idleTimer.current = window.setTimeout(() => setIdle(true), 2600);
  };
  useEffect(() => () => window.clearTimeout(idleTimer.current), []);

  const fullscreen = () => {
    if (document.fullscreenElement) void document.exitFullscreen();
    else void box.current?.requestFullscreen();
  };

  function onKey(event: React.KeyboardEvent) {
    const tag = (event.target as HTMLElement).tagName;
    if (tag === 'INPUT' || (tag === 'BUTTON' && (event.key === ' ' || event.key === 'Enter'))) return;
    const key = event.key.toLowerCase();
    if (key === 'k' || key === ' ') toggle();
    else if (key === 'f') fullscreen();
    else if (key === 'm') setMutedOn(!muted);
    else if (key === 'c' && captions) setShowCaptions((v) => !v);
    else if (key === 'arrowright') seek(time + 5);
    else if (key === 'arrowleft') seek(time - 5);
    else if (key === 'escape') setMenu(null);
    else return;
    event.preventDefault();
    wake();
  }

  function setMutedOn(value: boolean) {
    setMuted(value);
    if (video.current) video.current.muted = value;
  }

  const hidden = playing && idle && !menu;

  return (
    <div ref={box} className={`vp ${hidden ? 'is-idle' : ''}`} tabIndex={0} role="region"
         aria-label={`Video: ${title}`} onKeyDown={onKey} onMouseMove={wake}
         onMouseLeave={() => playing && setIdle(true)}>
      <video ref={video} className="vp__video" src={src} preload="metadata" playsInline
             onClick={() => { setMenu(null); toggle(); }}
             onPlay={() => { setPlaying(true); wake(); }} onPause={() => setPlaying(false)}
             onTimeUpdate={(e) => setTime(e.currentTarget.currentTime)}
             onLoadedMetadata={(e) => {
               setDuration(e.currentTarget.duration);
               const track = e.currentTarget.textTracks[0];
               if (track) track.mode = showCaptions ? 'showing' : 'hidden';
             }}
             onEnded={() => { setPlaying(false); onEnded?.(autoplay); }}>
        {captions && <track kind="captions" src={captions} srcLang="en" label="English" default />}
      </video>

      <div className="vp__controls">
        <div className="vp__bar" role="slider" tabIndex={-1} aria-label="Seek"
             aria-valuemin={0} aria-valuemax={Math.round(total)} aria-valuenow={Math.round(time)}>
          {parts.map((chapter, i) => {
            const end = i + 1 < parts.length ? parts[i + 1].start : total;
            const length = Math.max(0.01, end - chapter.start);
            const done = Math.max(0, Math.min(1, (time - chapter.start) / length));
            return (
              <button key={`${chapter.start}-${i}`} type="button" className="vp__segment"
                      style={{ flexGrow: length }} title={`${chapter.title} (${clock(chapter.start)})`}
                      aria-label={`Go to ${chapter.title}`}
                      onClick={(e) => {
                        const rect = e.currentTarget.getBoundingClientRect();
                        const share = e.clientX ? (e.clientX - rect.left) / rect.width : 0;
                        seek(chapter.start + length * share);
                      }}>
                <span style={{ width: `${done * 100}%` }} />
              </button>
            );
          })}
        </div>

        <div className="vp__row">
          <span className="vp__playwrap">
            <button type="button" className="vp__play" aria-label={playing ? 'Pause' : 'Play'} onClick={toggle}>
              {playing ? <Pause size={22} fill="currentColor" /> : <Play size={22} fill="currentColor" />}
            </button>
            <span className="vp__tip">{playing ? 'Pause' : 'Play'} <kbd>K</kbd></span>
          </span>
          <button type="button" className="vp__btn" aria-label={muted ? 'Unmute' : 'Mute'} onClick={() => setMutedOn(!muted)}>
            {muted || volume === 0 ? <VolumeX size={22} /> : <Volume2 size={22} />}
          </button>
          <input className="vp__volume" type="range" min={0} max={1} step={0.05} aria-label="Volume"
                 value={muted ? 0 : volume}
                 onChange={(e) => {
                   const v = Number(e.target.value);
                   setVolume(v); setMutedOn(v === 0);
                   if (video.current) video.current.volume = v;
                 }} />
          <span className="vp__time">{clock(time)} <span>/ {clock(total)}</span></span>
          <button type="button" className="vp__chapter" aria-haspopup="menu" aria-expanded={menu === 'chapters'}
                  onClick={() => setMenu(menu === 'chapters' ? null : 'chapters')}>
            <span>{current.title}</span> <ChevronRight size={16} />
          </button>

          <span className="vp__spacer" />

          {onEnded && (
            <button type="button" role="switch" aria-checked={autoplay} className={`vp__autoplay ${autoplay ? 'is-on' : ''}`}
                    aria-label="Autoplay next lesson" title={`Autoplay next lesson: ${autoplay ? 'on' : 'off'}`}
                    onClick={() => { localStorage.setItem(AUTOPLAY_KEY, String(!autoplay)); setAutoplay(!autoplay); }}>
              <span><Play size={9} fill="currentColor" /></span>
            </button>
          )}
          <button type="button" className={`vp__btn ${showCaptions ? 'is-on' : ''}`} disabled={!captions}
                  aria-pressed={showCaptions} aria-label="Captions" title="Captions (C)"
                  onClick={() => setShowCaptions((v) => !v)}>
            {showCaptions ? <Captions size={22} /> : <CaptionsOff size={22} />}
          </button>
          <button type="button" className="vp__btn" aria-label="Settings" title="Playback speed"
                  aria-expanded={menu === 'settings'}
                  onClick={() => setMenu(menu === 'settings' ? null : 'settings')}>
            <Settings size={21} />
          </button>
          {onTheater && (
            <button type="button" className={`vp__btn vp__theater ${theater ? 'is-on' : ''}`} aria-pressed={theater}
                    aria-label="Wide view" title="Wide view" onClick={onTheater}>
              <RectangleHorizontal size={22} />
            </button>
          )}
          <button type="button" className="vp__btn" aria-label={full ? 'Exit full screen' : 'Full screen'}
                  title="Full screen (F)" onClick={fullscreen}>
            {full ? <Minimize size={22} /> : <Maximize size={22} />}
          </button>
        </div>

        {menu === 'chapters' && (
          <ul className="vp__menu vp__menu--left" role="menu" aria-label="Chapters">
            {parts.map((chapter, i) => (
              <li key={`${chapter.start}-${i}`}>
                <button type="button" role="menuitem" className={chapter === current ? 'is-current' : ''}
                        onClick={() => { seek(chapter.start + 0.01); setMenu(null); }}>
                  <span>{chapter.title}</span><em>{clock(chapter.start)}</em>
                </button>
              </li>
            ))}
          </ul>
        )}
        {menu === 'settings' && (
          <ul className="vp__menu vp__menu--right" role="menu" aria-label="Playback speed">
            {SPEEDS.map((value) => (
              <li key={value}>
                <button type="button" role="menuitemradio" aria-checked={speed === value}
                        className={speed === value ? 'is-current' : ''}
                        onClick={() => {
                          setSpeed(value); setMenu(null);
                          if (video.current) video.current.playbackRate = value;
                        }}>
                  <span>{value === 1 ? 'Normal speed' : `${value}x speed`}</span>
                </button>
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  );
}
