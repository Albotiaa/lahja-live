import React from "react";
import { AbsoluteFill, Sequence, interpolate, staticFile, useCurrentFrame } from "remotion";
import { Audio } from "@remotion/media";
import { C } from "./lib";
import { End, ErrorRate, Logo, Mute, NoCaptions, Numbers, RealOutput } from "./Scenes";
import tl from "./timeline.json";

const S = tl.scenes;

/** Fine grid that fades toward the edges, plus one slow ring: the deck's shape language. */
const Backdrop: React.FC = () => {
  const f = useCurrentFrame();
  return (
    <AbsoluteFill style={{ background: C.navy }}>
      <AbsoluteFill
        style={{
          backgroundImage:
            "linear-gradient(rgba(147,180,255,0.07) 1px, transparent 1px), linear-gradient(90deg, rgba(147,180,255,0.07) 1px, transparent 1px)",
          backgroundSize: "96px 96px",
          backgroundPosition: `${interpolate(f, [0, tl.total], [0, -96])}px 0`,
          maskImage: "radial-gradient(ellipse 70% 65% at 50% 50%, black 20%, transparent 100%)",
        }}
      />
      <div
        style={{
          position: "absolute",
          width: 1500,
          height: 1500,
          borderRadius: "50%",
          boxShadow: "inset 0 0 0 2px rgba(147,180,255,0.12)",
          left: interpolate(f, [0, tl.total], [900, 520]),
          top: interpolate(f, [0, tl.total], [-200, 60]),
        }}
      />
    </AbsoluteFill>
  );
};

const at = (k: keyof typeof S) => ({ from: S[k][0], durationInFrames: S[k][1] - S[k][0] });

export const Main: React.FC = () => (
  <AbsoluteFill style={{ background: C.navy }}>
    <Backdrop />
    <Sequence name="Mute" {...at("mute")}><Mute /></Sequence>
    <Sequence name="No captions" {...at("none")}><NoCaptions /></Sequence>
    <Sequence name="Error rate" {...at("error")}><ErrorRate /></Sequence>
    <Sequence name="Logo" {...at("reveal")}><Logo /></Sequence>
    <Sequence name="Real output" {...at("real")}><RealOutput /></Sequence>
    <Sequence name="Numbers" {...at("numbers")}><Numbers /></Sequence>
    <Sequence name="End" {...at("end")}><End /></Sequence>
    <Audio src={staticFile("soundtrack.wav")} />
  </AbsoluteFill>
);
