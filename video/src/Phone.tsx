import React from "react";
import { staticFile, useCurrentFrame } from "remotion";
import { Video } from "@remotion/media";
import { C, OUT, arabic, mono, ramp } from "./lib";
import captions from "./captions.json";

type Pass = { t: number; committed: string[] };
const passes = (captions as { passes: Pass[] }).passes;

/** When each committed word first appeared, in clip seconds. Output is append-only (0 rewrites). */
const firstSeen: number[] = [];
let prev = 0;
for (const p of passes) {
  for (let k = prev; k < p.committed.length; k++) firstSeen[k] = p.t;
  prev = Math.max(prev, p.committed.length);
}
const allWords = passes[passes.length - 1].committed;
/** Position of each word inside the pass that produced it, for a small stagger. */
export const inPass = firstSeen.map((s, k) => k - firstSeen.indexOf(s));

export const W = 440;
export const H = 800;

/**
 * A phone playing the real @talal_sam TikTok LIVE recording.
 * clipStart: second of the recording at local frame 0.
 * showCaptions: render Lahja Live's real output at the times it was produced.
 */
export const Phone: React.FC<{
  clipStart: number;
  showCaptions: boolean;
  tiltFrom: number;
  tiltTo: number;
}> = ({ clipStart, showCaptions, tiltFrom, tiltTo }) => {
  const f = useCurrentFrame();
  const t = clipStart + f / 30;
  const visible = firstSeen
    .map((s, k) => ({ k, s }))
    .filter((w) => w.s <= t)
    .slice(-7);
  const caret = Math.floor(f / 15) % 2 === 0;

  return (
    <div style={{ perspective: 2200 }}>
      <div
        style={{
          width: W,
          height: H,
          borderRadius: 52,
          overflow: "hidden",
          position: "relative",
          background: C.navy2,
          boxShadow: `0 0 0 1.5px rgba(147,180,255,0.35), 0 40px 120px rgba(0,0,0,0.55)`,
          transform: `rotateY(${ramp(f, [0, 40], [tiltFrom, tiltTo])}deg) rotateX(${ramp(f, [0, 40], [7, 2])}deg)`,
          translate: `${ramp(f, [0, 34], [260, 0])}px 0`,
          opacity: ramp(f, [0, 14], [0, 1]),
        }}
      >
        <Video
          src={staticFile("live.mp4")}
          trimBefore={Math.round(clipStart * 30)}
          muted
          objectFit="cover"
          style={{ width: "100%", height: "100%" }}
        />
        {/* bottom fade so captions read over a light hoodie */}
        <div
          style={{
            position: "absolute",
            inset: 0,
            background:
              "linear-gradient(180deg, rgba(5,10,26,0) 48%, rgba(5,10,26,0.82) 100%)",
          }}
        />
        <div
          style={{
            position: "absolute",
            top: 30,
            left: 28,
            background: C.blue,
            color: C.white,
            fontFamily: mono,
            fontWeight: 500,
            fontSize: 18,
            padding: "6px 12px",
            borderRadius: 8,
            letterSpacing: "0.04em",
          }}
        >
          ● LIVE
        </div>
        <div
          style={{
            position: "absolute",
            left: 32,
            right: 32,
            bottom: 52,
            minHeight: 110,
            direction: "rtl",
            display: "flex",
            flexWrap: "wrap",
            alignContent: "flex-end",
            columnGap: 12,
            fontFamily: arabic,
            fontWeight: 600,
            fontSize: 38,
            lineHeight: 1.45,
            color: C.white,
          }}
        >
          {showCaptions ? (
            visible.map(({ k, s }) => {
              const appear = (s - clipStart) * 30 + inPass[k] * 2;
              return (
                <span
                  key={k}
                  style={{
                    display: "inline-block",
                    opacity: ramp(f, [appear, appear + 8], [0.25, 1]),
                    translate: `0 ${ramp(f, [appear, appear + 10], [10, 0], OUT)}px`,
                  }}
                >
                  {allWords[k]}
                </span>
              );
            })
          ) : (
            <span
              style={{
                width: 4,
                height: 40,
                borderRadius: 2,
                background: C.white,
                opacity: caret ? 0.8 : 0,
                alignSelf: "flex-end",
              }}
            />
          )}
        </div>
        {/* one light sweep across the glass as it lands */}
        <div
          style={{
            position: "absolute",
            inset: 0,
            background:
              "linear-gradient(110deg, rgba(255,255,255,0) 40%, rgba(255,255,255,0.16) 50%, rgba(255,255,255,0) 60%)",
            backgroundSize: "250% 100%",
            backgroundPosition: `${ramp(f, [10, 46], [120, -20])}% 0`,
          }}
        />
      </div>
    </div>
  );
};

export const wordTimes = firstSeen;
