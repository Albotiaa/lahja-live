import React from "react";
import { useCurrentFrame } from "remotion";
import { C, INOUT, Icon, Mark, OUT, Reveal, Shot, inter, mono, ramp } from "./lib";
import { Phone } from "./Phone";
import tl from "./timeline.json";

const S = tl.scenes;
const dur = (k: keyof typeof S) => S[k][1] - S[k][0];
const LEFT = 160;

const Col: React.FC<{ top?: number; width?: number; gap?: number; children: React.ReactNode }> = ({
  top,
  width = 1100,
  gap = 0,
  children,
}) => (
  <div
    style={{
      position: "absolute",
      left: LEFT,
      top: top ?? 0,
      bottom: top === undefined ? 0 : undefined,
      width,
      display: "flex",
      flexDirection: "column",
      justifyContent: "center",
      gap,
    }}
  >
    {children}
  </div>
);

/* 1. The habit */
export const Mute: React.FC = () => (
  <Shot dur={dur("mute")}>
    <Col width={1600}>
      <Reveal text="Many viewers watch" at={10} size={136} />
      <Reveal text="TikTok LIVE" at={22} size={136} />
      <Reveal text="with the sound off." at={42} size={136} color={C.sky} />
    </Col>
  </Shot>
);

/* 2. The gap */
export const NoCaptions: React.FC = () => (
  <Shot dur={dur("none")}>
    <Col width={980}>
      <Reveal text="Arabic streams" at={24} size={116} />
      <Reveal text="have no captions." at={36} size={116} color={C.sky} />
    </Col>
    <div style={{ position: "absolute", left: 1290, top: 140 }}>
      <Phone clipStart={0} showCaptions={false} tiltFrom={-30} tiltTo={-14} />
    </div>
  </Shot>
);

/* 3. Why it is hard: stock models fail on dialect */
export const ErrorRate: React.FC = () => {
  const f = useCurrentFrame();
  const v = ramp(f, [6, 70], [0, 41.5]);
  return (
    <Shot dur={dur("error")}>
      <Col width={1600} gap={8}>
        <div
          style={{
            fontFamily: inter,
            fontWeight: 500,
            fontSize: 300,
            letterSpacing: "-0.05em",
            color: C.white,
            fontVariantNumeric: "tabular-nums",
            lineHeight: 1,
            opacity: ramp(f, [4, 14], [0, 1]),
          }}
        >
          {v.toFixed(1)}%
        </div>
        <Reveal text="of characters wrong" at={30} size={76} color={C.soft} weight={400} />
        <div style={{ height: 28 }} />
        <div style={{ display: "flex", gap: 14 }}>
          {Array.from({ length: 10 }).map((_, i) => {
            const wrong = i >= 6;
            const s = 52 + i * 3;
            const hit = 80 + (i - 6) * 4;
            return (
              <div
                key={i}
                style={{
                  width: 64,
                  height: 64,
                  borderRadius: 12,
                  boxShadow: "inset 0 0 0 2px rgba(147,180,255,0.35)",
                  background: wrong
                    ? `rgba(242,119,122,${ramp(f, [hit, hit + 10], [0, 0.9])})`
                    : "transparent",
                  opacity: ramp(f, [s, s + 10], [0, 1]),
                  scale: ramp(f, [s, s + 14], [0.7, 1]),
                }}
              />
            );
          })}
        </div>
        <div style={{ height: 16 }} />
        <Reveal
          text="Stock Whisper on Saudi dialect speech"
          at={58}
          size={30}
          color={C.dim}
          weight={400}
          family={mono}
          tracking={0}
          stagger={2}
        />
      </Col>
    </Shot>
  );
};

/* 4. The answer */
export const Logo: React.FC = () => {
  const f = useCurrentFrame();
  const hit = 6;
  return (
    <Shot dur={dur("reveal")} push={0.02}>
      <div
        style={{
          position: "absolute",
          inset: 0,
          background: `radial-gradient(circle at 565px 490px, rgba(37,99,235,0.32), rgba(37,99,235,0) 42%)`,
          opacity: ramp(f, [hit, hit + 4, hit + 60], [0, 1, 0.25], INOUT),
        }}
      />
      {[0, 7].map((d) => {
        const r = ramp(f, [hit + d, hit + d + 70], [40, 1150]);
        return (
          <div
            key={d}
            style={{
              position: "absolute",
              left: 565 - r,
              top: 490 - r,
              width: r * 2,
              height: r * 2,
              borderRadius: "50%",
              border: `2px solid rgba(147,180,255,${ramp(f, [hit + d, hit + d + 70], [0.6, 0])})`,
            }}
          />
        );
      })}
      <div
        style={{
          position: "absolute",
          inset: 0,
          display: "flex",
          flexDirection: "column",
          alignItems: "center",
          justifyContent: "center",
          gap: 36,
        }}
      >
        <div style={{ display: "flex", alignItems: "center", gap: 40 }}>
          <div
            style={{
              scale: ramp(f, [hit, hit + 24], [0.55, 1]),
              opacity: ramp(f, [hit, hit + 8], [0, 1]),
              rotate: `${ramp(f, [hit, hit + 24], [-8, 0])}deg`,
            }}
          >
            <Mark size={150} />
          </div>
          <Reveal text="Lahja Live" at={hit + 8} size={168} weight={600} tracking={-0.045} />
        </div>
        <Reveal
          text="Live captions in the dialect being spoken"
          at={hit + 38}
          size={58}
          color={C.soft}
          weight={400}
          justify="center"
          stagger={2}
        />
      </div>
    </Shot>
  );
};

/* 5. Proof: the real output on a real stream */
const STEPS = ["Audio in", "Recogniser", "Word times", "Commit rule", "Show"];
export const RealOutput: React.FC = () => {
  const f = useCurrentFrame();
  const pulse = f < 110 ? -1 : ((f - 110) % 30) / 30;
  return (
    <Shot dur={dur("real")} push={0.025}>
      <Col width={1000} top={190} gap={0}>
        <Reveal text="Real output," at={18} size={108} />
        <Reveal text="on a real stream." at={30} size={108} color={C.sky} />
        <div style={{ height: 30 }} />
        <Reveal
          text="@talal_sam · TikTok LIVE · shared with permission"
          at={54}
          size={28}
          color={C.dim}
          weight={400}
          family={mono}
          tracking={0}
          stagger={2}
        />
      </Col>
      <div
        style={{
          position: "absolute",
          left: LEFT,
          top: 700,
          display: "flex",
          gap: 34,
        }}
      >
        {STEPS.map((s, i) => {
          const at = 84 + i * 6;
          const lit = pulse >= 0 && Math.abs(pulse * 5 - i - 0.5) < 0.6;
          return (
            <div
              key={s}
              style={{
                width: 150,
                display: "flex",
                flexDirection: "column",
                gap: 16,
                opacity: ramp(f, [at, at + 12], [0, 1]),
                translate: `0 ${ramp(f, [at, at + 18], [24, 0])}px`,
              }}
            >
              <div
                style={{
                  width: 76,
                  height: 76,
                  borderRadius: 18,
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "center",
                  background: lit ? C.blue : "rgba(147,180,255,0.08)",
                  boxShadow: "inset 0 0 0 1.5px rgba(147,180,255,0.25)",
                }}
              >
                <Icon i={i} size={40} color={lit ? C.white : C.sky} />
              </div>
              <div style={{ fontFamily: inter, fontSize: 24, color: lit ? C.white : C.soft }}>
                {s}
              </div>
            </div>
          );
        })}
      </div>
      <div
        style={{
          position: "absolute",
          left: LEFT,
          top: 880,
          fontFamily: mono,
          fontSize: 24,
          color: C.dim,
          opacity: ramp(f, [118, 130], [0, 1]),
        }}
      >
        One decoding pass every second
      </div>
      <div style={{ position: "absolute", left: 1300, top: 140 }}>
        <Phone clipStart={tl.clipOffset} showCaptions tiltFrom={-18} tiltTo={-4} />
      </div>
    </Shot>
  );
};

/* 6. The honest numbers */
const STATS: { from: number; to: number; fmt: (v: number) => string; label: string }[] = [
  { from: 41.5, to: 22.3, fmt: (v) => `${v.toFixed(1)}%`, label: "characters wrong on Saudi speech, down from 41.5%" },
  { from: 0, to: 1.1, fmt: (v) => `${v.toFixed(1)}%`, label: "of words rewritten after they appear on screen" },
  { from: 0, to: 1.0, fmt: (v) => `${v.toFixed(1)} s`, label: "caption delay on a free Colab GPU" },
];
export const Numbers: React.FC = () => {
  const f = useCurrentFrame();
  return (
    <Shot dur={dur("numbers")} push={0.02}>
      <div
        style={{
          position: "absolute",
          left: LEFT,
          top: 330,
          fontFamily: mono,
          fontSize: 28,
          color: C.dim,
          opacity: ramp(f, [4, 16], [0, 1]),
        }}
      >
        What we measured
      </div>
      {STATS.map((s, i) => {
        const at = 10 + i * 34;
        return (
          <div
            key={i}
            style={{
              position: "absolute",
              left: LEFT + i * 580,
              top: 420,
              width: 500,
              opacity: ramp(f, [at, at + 10], [0, 1]),
              translate: `0 ${ramp(f, [at, at + 24], [40, 0])}px`,
            }}
          >
            <div
              style={{
                fontFamily: inter,
                fontWeight: 500,
                fontSize: 136,
                letterSpacing: "-0.05em",
                color: C.white,
                fontVariantNumeric: "tabular-nums",
                lineHeight: 1,
              }}
            >
              {s.fmt(ramp(f, [at, at + 30], [s.from, s.to]))}
            </div>
            <div style={{ height: 3, background: C.blue, width: ramp(f, [at + 6, at + 36], [0, 120]), margin: "28px 0" }} />
            <div style={{ fontFamily: inter, fontSize: 36, lineHeight: 1.3, color: C.soft }}>{s.label}</div>
          </div>
        );
      })}
    </Shot>
  );
};

/* 7. Sign-off */
export const End: React.FC = () => {
  const f = useCurrentFrame();
  return (
    <Shot dur={dur("end")} push={0.015}>
      <div
        style={{
          position: "absolute",
          inset: 0,
          display: "flex",
          flexDirection: "column",
          alignItems: "center",
          justifyContent: "center",
          gap: 40,
        }}
      >
        <div
          style={{
            display: "flex",
            alignItems: "center",
            gap: 30,
            opacity: ramp(f, [4, 16], [0, 1]),
            scale: ramp(f, [4, 30], [0.94, 1], OUT),
          }}
        >
          <Mark size={104} />
          <div style={{ fontFamily: inter, fontWeight: 600, fontSize: 116, letterSpacing: "-0.045em", color: C.white }}>
            Lahja Live
          </div>
        </div>
        <div
          style={{
            fontFamily: mono,
            fontSize: 28,
            color: C.dim,
            opacity: ramp(f, [16, 28], [0, 1]),
          }}
        >
          Abdulrahman Alboti · AIN4312 · Bahçeşehir University
        </div>
      </div>
    </Shot>
  );
};
