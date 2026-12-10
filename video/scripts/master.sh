#!/bin/sh
# Render the soundtrack, then set its level: about -19 LUFS integrated, true peak no higher than -1 dBTP.
set -e
cd "$(dirname "$0")/.."
TMP=$(mktemp -d)
FIXED=0 OUT=$TMP/raw.wav node scripts/sound.mjs >/dev/null
M=$(ffmpeg -hide_banner -nostats -i $TMP/raw.wav -af ebur128=peak=true -f null - 2>&1)
I=$(echo "$M" | grep -E '^\s+I:' | awk '{print $2}')
TP=$(echo "$M" | grep -E '^\s+Peak:' | tail -1 | awk '{print $2}')
G=$(python3 -c "print(round(min(-19-($I), -1-($TP)),2))")
FIXED=$G node scripts/sound.mjs >/dev/null
echo "raw I=$I LUFS TP=$TP dBTP -> gain $G dB"
ffmpeg -hide_banner -nostats -i public/soundtrack.wav -af ebur128=peak=true -f null - 2>&1 | grep -E '^\s+(I:|Peak:)'
rm -rf $TMP
