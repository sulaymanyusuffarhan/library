import React from "react";
import Hls from "hls.js";

interface Props {
  src: string;
  kind: "tv" | "radio";
  onError?: () => void;
}

/** Adaptive HLS player for authorised live/VOD streams. Falls back to native HLS where available. */
export default function HlsPlayer({ src, kind, onError }: Props) {
  const mediaRef = React.useRef<HTMLVideoElement | HTMLAudioElement | null>(null);
  const hlsRef = React.useRef<Hls | null>(null);
  const [levels, setLevels] = React.useState<Array<{ bitrate: number; height?: number }>>([]);
  const [level, setLevel] = React.useState<number>(-1);
  const [unsupported, setUnsupported] = React.useState(false);

  React.useEffect(() => {
    const media = mediaRef.current;
    if (!media) return;
    setUnsupported(false);
    setLevels([]);
    setLevel(-1);

    const report = () => onError?.();
    const canNative = media.canPlayType("application/vnd.apple.mpegurl") !== "";

    if (Hls.isSupported()) {
      const hls = new Hls({ lowLatencyMode: true, backBufferLength: 30 });
      hlsRef.current = hls;
      hls.loadSource(src);
      hls.attachMedia(media);
      hls.on(Hls.Events.MANIFEST_PARSED, (_evt, data) => setLevels(data.levels ?? []));
      hls.on(Hls.Events.ERROR, (_evt, data) => {
        if (!data.fatal) return;
        report();
        if (data.type === Hls.ErrorTypes.NETWORK_ERROR) hls.startLoad();
        else if (data.type === Hls.ErrorTypes.MEDIA_ERROR) hls.recoverMediaError();
        else hls.destroy();
      });
      return () => { hls.destroy(); hlsRef.current = null; };
    }
    if (canNative) {
      media.src = src;
      const onNativeError = () => report();
      media.addEventListener("error", onNativeError);
      return () => media.removeEventListener("error", onNativeError);
    }
    setUnsupported(true);
    return undefined;
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [src]);

  React.useEffect(() => {
    if (hlsRef.current) hlsRef.current.currentLevel = level;
  }, [level]);

  if (unsupported) {
    return <div className="notice">This browser cannot play HLS. Try a current Safari, Chrome or Firefox build.</div>;
  }

  const media = kind === "radio"
    ? <audio ref={mediaRef as React.RefObject<HTMLAudioElement>} controls style={{ width: "100%" }} />
    : <video ref={mediaRef as React.RefObject<HTMLVideoElement>} controls playsInline style={{ width: "100%", height: "100%" }} />;

  return (
    <div className={kind === "radio" ? "radio-player" : "player-frame"}>
      {media}
      {levels.length > 0 && (
        <label style={{ display: "flex", gap: 8, alignItems: "center", marginTop: 8, fontSize: 12 }}>
          Quality
          <select value={level} onChange={(e) => setLevel(Number(e.target.value))} aria-label="Stream quality">
            <option value={-1}>Auto</option>
            {levels.map((l, i) => (
              <option key={`${l.bitrate}-${i}`} value={i}>{l.height ? `${l.height}p · ` : ""}{Math.round(l.bitrate / 1000)} kbps</option>
            ))}
          </select>
        </label>
      )}
    </div>
  );
}
