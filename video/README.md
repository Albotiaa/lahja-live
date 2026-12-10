# Lahja Live opening video

A 40-second motion piece that opens the presentation (slide 0). It is built in code with
[Remotion](https://www.remotion.dev): no stock footage, no music library, no AI video.

- **Footage:** the @talal_sam TikTok LIVE test recording (`site/live.mp4`, copied into
  `public/` by `npm run assets`), shown with the permission he gave.
- **Captions in the phone:** Lahja Live's real output for that clip (`src/captions.json`,
  copied from `site/live-captions.json`), shown at the moment each word was produced.
- **Numbers:** the report's figures. Gulf CER 41.5 → 22.3%, 1.1% of words rewritten, and the
  1.0 s caption delay of the post-freeze Colab T4 demo.
- **Sound:** synthesised by `scripts/sound.mjs`. It makes a low ambient pad and sound effects
  (ticks, whooshes, a riser and hit, caption pops, bells), each timed to a frame from
  `src/timeline.json`. `scripts/master.sh` sets the level (about −19 LUFS target, true peak
  −1 dBTP; the result is peak-limited near −21.6 LUFS).

## Build

```sh
npm i
npm run sound    # copies the clip into public/ and writes public/soundtrack.wav
npm run render   # writes out/lahja-live-opener.mp4
```

The finished file is also kept at `site/lahja-live-opener.mp4`.

Headless Chrome fails to start when the project path contains a space (`icudtl.dat not
found in bundle`). Copy
`node_modules/.remotion/chrome-headless-shell/*/mac-arm64/chrome-headless-shell-mac-arm64`
to a path without spaces and pass `--browser-executable=<that path>/chrome-headless-shell`.
