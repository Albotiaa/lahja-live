import React from "react";
import { Easing, interpolate, useCurrentFrame } from "remotion";
import { loadFont as loadInter } from "@remotion/google-fonts/Inter";
import { loadFont as loadMono } from "@remotion/google-fonts/IBMPlexMono";
import { loadFont as loadArabic } from "@remotion/google-fonts/NotoSansArabic";

export const inter = loadInter("normal", {
  weights: ["400", "500", "600"],
  subsets: ["latin"],
}).fontFamily;
export const mono = loadMono("normal", {
  weights: ["400", "500"],
  subsets: ["latin"],
}).fontFamily;
export const arabic = loadArabic("normal", {
  weights: ["500", "600"],
  subsets: ["arabic"],
}).fontFamily;

export const C = {
  navy: "#0B1530",
  navy2: "#131F41",
  blue: "#2563EB",
  sky: "#93B4FF",
  white: "#FFFFFF",
  soft: "#C2CFE8",
  dim: "#6F7FA3",
};

// Expo-out: fast start, long settle. The house curve for every move.
export const OUT = Easing.bezier(0.16, 1, 0.3, 1);
export const INOUT = Easing.bezier(0.65, 0, 0.35, 1);

export const ramp = (
  f: number,
  input: number[],
  output: number[],
  easing = OUT,
) =>
  interpolate(f, input, output, {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
    easing,
  });

/** Scene wrapper: fade in, fade out with a little blur, slow camera push. */
export const Shot: React.FC<{
  dur: number;
  push?: number;
  children: React.ReactNode;
}> = ({ dur, push = 0.035, children }) => {
  const f = useCurrentFrame();
  return (
    <div
      style={{
        position: "absolute",
        inset: 0,
        opacity: interpolate(f, [0, 8, dur - 12, dur], [0, 1, 1, 0], {
          extrapolateLeft: "clamp",
          extrapolateRight: "clamp",
        }),
        filter: `blur(${ramp(f, [dur - 12, dur], [0, 12], INOUT)}px)`,
        scale: interpolate(f, [0, dur], [1, 1 + push]),
      }}
    >
      {children}
    </div>
  );
};

/** Words rise out of a mask, one after another, sharpening as they land. */
export const Reveal: React.FC<{
  text: string;
  at: number;
  size: number;
  color?: string;
  weight?: number;
  family?: string;
  stagger?: number;
  tracking?: number;
  justify?: "flex-start" | "center";
}> = ({
  text,
  at,
  size,
  color = C.white,
  weight = 500,
  family = inter,
  stagger = 3,
  tracking = -0.035,
  justify = "flex-start",
}) => {
  const f = useCurrentFrame();
  const words = text.split(" ");
  return (
    <div
      style={{
        fontFamily: family,
        fontSize: size,
        fontWeight: weight,
        color,
        letterSpacing: `${tracking}em`,
        lineHeight: 1.08,
        display: "flex",
        flexWrap: "wrap",
        justifyContent: justify,
        columnGap: "0.26em",
      }}
    >
      {words.map((w, i) => {
        const s = at + i * stagger;
        return (
          <span
            key={i}
            style={{
              display: "inline-block",
              overflow: "hidden",
              paddingBottom: "0.12em",
              marginBottom: "-0.12em",
            }}
          >
            <span
              style={{
                display: "inline-block",
                translate: `0 ${ramp(f, [s, s + 22], [105, 0])}%`,
                filter: `blur(${ramp(f, [s, s + 18], [10, 0])}px)`,
                opacity: ramp(f, [s, s + 10], [0, 1]),
              }}
            >
              {w}
            </span>
          </span>
        );
      })}
    </div>
  );
};

export const Mark: React.FC<{ size: number }> = ({ size }) => (
  <div
    style={{
      width: size,
      height: size,
      borderRadius: size * 0.26,
      background: C.blue,
      display: "flex",
      flexDirection: "column",
      justifyContent: "center",
      paddingLeft: size * 0.24,
      gap: size * 0.13,
    }}
  >
    <div
      style={{
        width: size * 0.52,
        height: size * 0.09,
        borderRadius: size,
        background: C.white,
      }}
    />
    <div
      style={{
        width: size * 0.32,
        height: size * 0.09,
        borderRadius: size,
        background: C.white,
        opacity: 0.6,
      }}
    />
  </div>
);

export const ICONS = [
  '<path d="M8 20v8M15 14v20M22 8v32M29 16v16M36 11v26M43 20v8"/>',
  '<rect x="12" y="12" width="24" height="24" rx="4"/><path d="M18 12V6M30 12V6M18 42v-6M30 42v-6M12 18H6M12 30H6M42 18h-6M42 30h-6M19 24h10"/>',
  '<path d="M4 36h40"/><rect x="6" y="16" width="12" height="9" rx="2"/><rect x="21" y="16" width="8" height="9" rx="2"/><rect x="32" y="16" width="10" height="9" rx="2"/><path d="M12 31v10M25 31v10M37 31v10"/>',
  '<path d="M6 12h24M6 22h16M6 32h10M26 32l6 6 11-13"/>',
  '<rect x="5" y="8" width="38" height="27" rx="3"/><path d="M14 41h20M17 20h19M25 27h11"/>',
];

export const Icon: React.FC<{ i: number; size: number; color: string }> = ({
  i,
  size,
  color,
}) => (
  <svg
    width={size}
    height={size}
    viewBox="0 0 48 48"
    fill="none"
    stroke={color}
    strokeWidth={2.5}
    strokeLinecap="round"
    strokeLinejoin="round"
    dangerouslySetInnerHTML={{ __html: ICONS[i] }}
  />
);
