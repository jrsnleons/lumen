# Lumen: beginner-friendly DMX controller (build plan, drafted by Opus 5.5)

## Hardware (found on this Mac)
- DMX adapter: generic FTDI FT232 "Open DMX" clone (VID 0403, PID 6001, "USB <-> Serial"), port `/dev/cu.usbserial-10`, Apple DriverKit FTDI driver. Label: "DMX512 USB, RNScorp".
- Hardware controller on the same line: Phoenix ST. Only one sender at a time.
- PTZ camera: 192.168.254.122, HTTP 80 (`Server: vb`), RTSP 554 (GStreamer). Anonymous paths `/1`, `/stream1`, `/live/av0` return 404, so credentials or the correct path are still needed.
- Python `cv2` is not installed. Use plain pixel math instead.

## Stack
- Node 24, plain JavaScript (ESM).
- Libraries: `serialport`, `ws`, `zod`, `jpeg-js`, `@anthropic-ai/sdk` (optional), `dotenv`.
- Built-in `node:http` server, plus a plain HTML/CSS/JS front end with no build step.
- `ffmpeg` reads the RTSP camera stream as raw rgb24 frames.
- Start the app with `caffeinate -is node server/index.js` so the Mac doesn't sleep and stop DMX output.
- The server binds to 127.0.0.1:8080 by default.

## Layout
```
server/    index, config, http, ws
           store/                 schemas, show-store (atomic save + backups)
           dmx/                   universe, detect, output-loop
           dmx/drivers/           sim, open-dmx, enttec-pro
           engine/                engine, fixture-render, color, effects/*, sequencer, cues, tempo, builtins
           camera/                camera (RTSP/snapshot/sim), frames, mapper, vision-claude, sim-rig
           status/                status-writer
public/    index.html, app.js, views/*, components/*
scripts/   probe-dmx, camera-probe, statusline
test/      *.test.js
data/      config.json, show.json, profiles/, backups/, status.json   (gitignored)
```

## Key rules
- **Engine layers, bottom to top:**
  1. Profile defaults
  2. Active scene or cue (crossfaded)
  3. Effects and chases
  4. Programmer (manual edits; wins until "Release")

  Then apply group masters, then the grand master, then blackout (forces intensity to 0).
- **Fixture render:**
  - If a fixture has no dimmer channel, scale its colour channels by intensity instead.
  - Optionally derive the white channel from RGB: w = min(r,g,b), subtracted from each.
  - Strobe and mode channels stay at their default ("open", manual mode).
  - Support 16-bit channels and inverted channels.
- **Output loop:**
  - Default 30 Hz (20–40 allowed); always send all 512 channels.
  - If the adapter disappears, reconnect every 2 s.
- **Open DMX on macOS:**
  - Serial settings: 250000 baud, 8N2.
  - Each frame: wait until both the drain and the wire time (22.6 ms + 1 ms) have passed since the last frame started, then BREAK ~1 ms, then write 513 bytes (start code 0 first).
  - Fallback break method: switch to 90000 baud and write one `0x00`.
  - RTS on/off is a setting you can toggle.
  - Do not install FTDI's D2XX driver.
- **ENTTEC Pro:** send `7E 06 01 02 00 <512 bytes> E7`.

## Data model
- **Profiles:** a list of channels. Each has an `offset` and an `attr` (intensity, red, green, blue, white, amber, uv, strobe, mode, pan, tilt, ...). Optional: `default`, `fine`, `invert`, `ranges`.
- **Fixtures:** profile, start address, position (x and y from 0 to 1), groups.
- **Scenes:** a list of values, each with a target (all, group or fixture) and attributes; optional effects; a fade time.
- **Effects:** rainbow, pulse, strobe, wave, chase, sparkle.
  - `spread` is the delay between lights.
  - `order` is x, y, patch order or random.
- **Chases:** steps, each with a fade and a hold. Modes: loop, bounce or once. `offsetMs` sets the delay from one light to the next.
- **Cue lists:** each cue has a scene, chases, a fade-in time and an optional auto-follow time.
- **Built-in scenes:** Warm, Cool White, Chill, Party, Red Alert, Sunset, Focus.

## Camera auto-mapping
1. Measure camera latency by turning all channels on.
2. Coarse sweep in blocks of 16 channels.
3. For each block that responded, test each channel twice: alone, and with the rest of the block on but that channel off.
4. Classify each channel: dimmer, colour, strobe, pan/tilt or other.
5. Group channels into fixtures, using position jumps and repeated dimmers as boundaries.
6. Match each fixture to a profile.
7. Set the layout from where each light's glow appears in the camera image.
8. Show a review table, then apply.

Pixel math: subtract a baseline frame, threshold above the noise, keep the largest connected blob, take its weighted centre and its hue.

Manual fallback: an "Address Finder" that steps one channel at a time while you say what lit up.

Claude vision (claude-sonnet-5-5) is optional and needs your consent. It only gives hints.

## Milestones
| # | Deliverable |
|---|---|
| M0 | Scaffold and adapter probe |
| M1 | Drivers, output loop, DMX monitor, test patterns |
| M2 | Profiles, fixtures, engine, Lights and Patch screens |
| M3 | Scenes, persistence, Play screen |
| M4 | Effects, sequencer, tap tempo, strobe cap |
| M5 | Cue lists |
| M6 | Camera readers and simulated camera |
| M7 | Auto-mapper and review screen (end-to-end test against a simulated rig) |
| M8 | Claude vision hints |
| M9 | Status-line mod: `data/status.json` plus `scripts/statusline.js`. Adding it to `~/.claude/settings.json` needs your approval. |

## Open questions
- Fixture count and type, and the DMX mode and address shown on each fixture's own display.
- Camera credentials, or the correct RTSP path. Is it OK to use one PTZ preset? Can exposure be set to manual?
- Can the room be dimmed during mapping?
- Use Claude vision? Is `ANTHROPIC_API_KEY` set?
- Should the app be reachable from a phone on the network?
- Final project folder.
