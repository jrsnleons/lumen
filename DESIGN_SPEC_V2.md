# Lumen 2 design spec: live lighting console for LWNRA (planned by Opus 5.5, high effort)

Design Read: a live show-control workspace for one church operator plus Sunday volunteers, calm macOS pro-app style (sidebars, inspector, dense type). Dials ENERGY 1 / RHYTHM 2 / MOTION 1.
- ENERGY 1: the stage lights are the show; chrome stays quiet.
- RHYTHM 2: one shared frame, but Live, editors, volunteer and setup screens differ in layout.
- MOTION 1: only the stage preview moves (mirrors DMX); UI transitions are 120 ms fades.

Research basis (Lightkey release notes): Live view pages of cue buttons in frames; priorities on pages/frames/buttons; "Always active" cue groups; presets combined with relative effects; modifiers Speed, Dimmer, Fade Time, Time Offset; effects with time-offset spread, custom fixture order, fanning, beat sync, continuing across cues; editable fade curves; Blind and Freeze; tap tempo, MIDI Clock, Ableton Link. HTP/LTP merge from grandMA/Eos conventions. Borrow the control model, not Lightkey's look.

## 1. Control model
Fixtures (target, 19 individual): C1–C8 par-7ch at 1,8,15,22,29,36,43,50 · L1–L3 par-dgrb-6ch at 57,63,69 · R1–R3 at 75,81,87 · U1–U5 par-7ch at 93,100,107,114,121.
Grouped mode (today): Centre @1, Sides @17, Floor @33. Each group is one linked fixture drawn as its pars joined by a 2 px bar; clicking one selects all; effects spread across 3 units. Setup switches modes.

Group pool (pick keys G + number; a fixture can be in many groups; save with ⌘G):
1 All (19) · 2 Centre C1–C8 · 3 Sides L1–L3,R1–R3 · 4 Left · 5 Right · 6 Floor U1–U5 · 7 Centre odd C1,C3,C5,C7 · 8 Centre even.

Selection → Programmer → apply. Clicking lenses/groups selects; palettes or edits write to the Programmer, which outputs at once on top of everything (fade 0 s by default, so "turn a group a colour right away" is one click). Clear (⌫): first clears selection, second clears values (released with the global transition).

Palettes by type (cues reference palettes, so editing "Warm" updates every cue):
- Colour: Warm white #FF9A4D (W 60%), Cool white #A9C4FF, Red #FF0A0A, Orange #FF6A00, Amber #FFB000, Green #12E04A, Teal #00D0B8, Blue #1F4DFF, Purple #8A2BFF, Pink #FF2DA0.
- Intensity: 0, 25, 50, 75, Full.
- Motion: saved effects.
- Looks: all attributes across groups (v1's 8 looks).

Playbacks: anything that can be on (Live button, Main cuelist, Follow screen). A playback owns only the fixture attributes recorded in it (record keeps changed values only). Merge: priority Programmer > High > Normal > Base; same priority = latest activated wins per attribute (LTP); a playback may be Intensity HTP (flash buttons). Intensity effects are relative (multiply what's under). Release (per-playback release fade, default 2 s) falls back to the next lower source, else Home (dark, colour white). Exclusive frames allow one button at a time; "Base looks" is exclusive and always active. Executors: 8 fader slots F1–F8 pointing at playbacks; fader scales that playback's intensity.

Cuelists = run sheet. Main cuelist is a tracking playback at Base priority. Cue triggers: Wait for GO, Follow previous (+ wait), At time.

Live pages: 8×4 button grid; pages Sunday, Youth, Specials (⌥1–⌥3). Sunday page:
- Row 1 frame "Base looks · one at a time" (keys 1–8): Warm Worship, Cool White, Chill, Sunset, Party, Red Alert, Focus / Preaching, Altar Call.
- Row 2 frame "Moving colour" (⇧1–⇧8): Sides · Warm to Rose chase, Centre · Slow rainbow, Floor · Breathe, All · Colour wave, Centre · White sparkle, Sides · Blue–Purple cycle, 2 empty slots.
- Row 3 frame "Accents": Flash Centre, Flash Sides, Flash Floor, Floor off, Sides off, Strobe All · 8 Hz.
- Row 4 empty.

"Sides chase while Centre holds warm" in 3 clicks (Warm Worship on as Base): 1 click group Sides; 2 click Motion palette "Warm to Rose chase" (Sides move now, in Programmer); 3 Record (⌘R) → next free Live slot "Sides · Warm to Rose chase", Normal priority, running; Programmer clears. Centre and Floor never left Warm Worship.

Engine notes: per-fixture units; playback stack of owned (fixture, attribute) values + priority + activation time; per-playback effect instances; Follow is a playback source; strobe/program channels never written (strobe = dimmer flashing, 10 Hz cap).

## 2. Effect engine
Templates: Colour (Colour cycle, Colour chase, Colour wave, Rainbow, Colour sparkle); Intensity (Breathe, Intensity chase, Sine wave, Sparkle); Strobe (capped 10 Hz, confirm sheet, "10 Hz max" note).
Inspector parameters in order: Targets "Sides · 6 lights" + Use selection · Rate segmented Free | Tempo (Free "4.0 s per cycle"; Tempo "1 cycle every [2] beats", chips ¼ ½ 1 2 4 8) · Size 0–100% · Spread 0–360° with caption "Each light 60° behind the last" · Order Left to right | Right to left | Centre out | Outside in | Random + Shuffle · Wings Off | 2 | 3 · Blocks 1–6 · Colours 2–8 swatches linked to palette names · Smoothness 0–100% "0 cuts, 100 blends fully" · Direction Forward | Back | Bounce · Effect fade In 2 s · Out 2 s · Speed group None | A | B.
Overlay: per fixture at most one colour effect + one relative intensity effect; inspector shows "Running on Sides: Colour chase (colour) + Breathe (intensity)". Any effect can be saved as a Motion palette or recorded.

## 3. Transitions
Global (toolbar): Snap · 0.5 · 1 · 2 · 5 s + Custom; keys [ ]. Curves: Linear, Smooth, Ease in, Ease out, Snap at start, Snap at end, + 2-handle bezier editor. Per cue: fade in, fade out, delay, curve, optional split intensity/colour fades. Per playback: fade override + release fade. Programmer fade 0 s default. Blackout out 0 s, in 1 s. Faders modifiers: Fade rate 0.25×–4×, Speed A, Speed B, Tempo (tap, ½, ×2). A fading cue shows a 2 px progress bar on its button and row.

## 4. Artboards (1440×900 dark unless noted)
Shared frame:
- Toolbar y 0–52 surface-1: left "Lumen" (13 semibold) + show menu "Sunday service"; centre workspace segmented 28 tall: Live · Program · Effects · Cues · Faders · Follow · Setup (⌘1–⌘7); right: tempo "72 BPM" (placeholder) + 4 beat lenses + Tap (T), toggles "Blind" (K) and "Freeze" (F), status pill "Live · USB adapter", lock "Operator", "?".
- Left sidebar 240: "Groups" pool, rows 28 tall: number, name, lens strip, count.
- Executor bar y 768–900 surface-1, top separator: Main (264 wide) "Sunday service", "Now: 2 Worship", "Next: 2.5 Worship: fast song", GO 120×56 (Space), Back (⇧Space); 8 executor slots 96×116 (name, lens strip, 80-wide horizontal fader with %, keycap F1–F8); Transition block 168 (chips + Curve popup); Grand master 112 "Master 85%" ↑ ↓; Blackout 112×56 danger outline, keycap B.

A1 Live — Warm Worship + Sides chase running. Stage view x 240–1120, y 52–352: C1–C8 28 px lenses across top filled #FF9A3C; L1–L3 and R1–R3 vertical columns at edges mid-chase in #FF9A3C and #FF2D6A; U1–U5 bottom row #FF6A1E; captions Centre truss / Left / Right / Floor. Live grid y 352–768: page tabs Sunday | Youth | Specials; buttons 102×84 gap 8 radius 8 with name, lens strip, keycap, fade ("2 s"); active = 2 px text-1 border + surface-3 fill; frame labels 11 text-2 above rows. Right sidebar 320: Palettes segmented Looks | Colour | Intensity | Motion showing Colour chips 68×56 in 4 columns; Programmer card "Programmer is empty. Click a light or a group to start."

A2 Program — Centre odd selected. Stage 880×420 with blue selection rings on C1,C3,C5,C7 numbered 1–4. Fixture sheet below, rows 24: # · Name · Addr · Int · Colour · Effect · Source (Programmer values in accent text, Source "Programmer"; others "Warm Worship"). Inspector: colour wheel 240, H/S fields, R G B W sliders, note "No white channel on side pars", "Fan across selection" from #FF9A3C to #FF2D6A, intensity fader + 0 · 25 · 50 · 75 · Full, "Programmer fade: Instant", buttons Clear (⌫), Record (R), Save group (⌘G).

A3 Effects — editing "Sides · Warm to Rose chase". Left 240 template library rows with 32×16 waveform glyph + name. Centre: stage 880×260 with order numbers on target lenses; phase timeline 880×220, one row per light L1–R3 showing one cycle as colour bands shifted by spread, with playhead. Inspector: §2 parameters, then "Intensity layer: + Add Breathe", buttons Save as Motion palette, Record to Live (R), Stop effect.

A4 Cues — run sheet editor. Sidebar "Cuelists": Sunday service (6 cues), Youth night (0). Table rows 32: # · Name · Trigger · Fade in · Fade out · Curve · Contents (lens strip) · Note:
1 Walk-in · Warm Worship · GO · 4 s
2 Worship · Sunset · GO · 3 s · current
2.5 Worship: fast song · Follow + 0 s · 2 s · adds Sides chase
3 Preaching · Focus · GO · 3 s · releases Sides chase
4 Altar Call · GO · 5 s
5 Dismissal · Cool White · GO · 3 s
Inspector: cue 3 fields, curve editor 200×120, contents "Centre · Focus white · Full", "Sides · Warm white · 55%", "Floor · Warm · 25%", "Releases: Sides chase".

A5 Faders — segmented Executors | DMX channels (Executors). 8 strips 112 wide, faders 440 tall: name, lens strip, Go / Pause / Flash, priority label, F-key. Modifier strips: Speed A, Speed B, Fade rate, Programmer, Grand master (96 wide). (DMX channels view = per-channel page with strobe/program locked.)

A6 Volunteer (Mac) — simpler frame. Toolbar: "Lumen", status pill, "Volunteer · hold 2 s to unlock". Left 832: Looks (row 1 buttons) 4×2 at 196×150, names 22 px. Right 536: run sheet rows 64; prompt "Press GO when the pastor walks up."; GO 536×160; Back 536×56. Bottom: transition chips, Master, Blackout. Footer "Lights doing something odd? Press Blackout, then pick a look." Only buttons marked "Show to volunteers" appear.

A7 Volunteer on iPad 1180×820 — same content; GO 1132×128 top with Back 160×128 (fit them in the row); Looks 4×2; targets ≥44 px; no keycaps.

A8 Follow — Follow is a playback. Left 520: source popup "[ProPresenter NDI source]"; Owns: Centre, Sides, Floor toggles; Priority Normal; Response "1.5 s"; Colour strength "60%"; Ignore white text; Ignore black. Preview 800×450 with zones: left band → L1–L3, right band → R1–R3, 8 columns across top → C1–C8, bottom strip → U1–U5; sampled swatch per zone.

A9 Setup — LIGHT theme, adapter error. Sidebar: Patch & output, Groups, Show defaults, Keyboard, Follow screen, Modes & PIN, Backups. Output card (1 px danger border): "The USB adapter stopped responding." / "Unplug it for 10 seconds, then plug it back in. Lumen reconnects by itself." Buttons Try again, Use practice mode; caption "/dev/cu.usbserial-10 · FTDI 0403:6001". Address plan segmented Grouped (3 addresses, today) | Individual (19 addresses). Patch table 19 rows: Name · Profile · Address · Channels · Flash. Notes "Set each par's address on its own menu before switching." and "Only one controller can drive the lights. Turn off the Phoenix ST first."

A10 Shortcuts overlay — A1 under 60% scrim; panel 960×640, four columns matching §7; footer "Change keys in Setup → Keyboard. Press ? or Esc to close."

A11 States board — sheets 420 wide: Unlock ("Enter the 4-digit PIN, or hold the lock button for 2 seconds."); Start strobe? ("Strobe can trigger seizures in people with photosensitive epilepsy. Lumen limits it to 10 flashes a second. Check with the service leader first." Cancel default, Start strobe); Record to Live (name field, slot picker, segmented "Changed values only | Everything selected", priority popup, Fade). Tiles 400×240: Empty page "This page has no buttons. Select lights, set them, then press Record."; Empty cuelist "Youth night has no cues. Press Record while this list is open to add the first."; No NDI "No NDI source found. Check ProPresenter's NDI output is on and on this network."; Grouped-mode stage (3 linked lenses); iPad loading "Connecting to the lighting Mac…"; Connection lost "Lost connection to Lumen. The lights keep their last state. Reconnecting."

## 5. Tokens
Dark: bg #0E0E10 · surface-1 #1C1C1E · surface-2 #2C2C2E · surface-3 #3A3A3C · separator #38383A · text-1 #F5F5F7 · text-2 #AEAEB2 · text-3 #8E8E93 (only on bg/surface-1) · accent fill #0A84FF (rings, selection only) · accent text #409CFF · GO #30D158 with black text · danger #FF453A · practice #FF9F0A.
Light: bg #F2F2F7 · surface-1 #FFFFFF · surface-2 #E5E5EA · surface-3 #D1D1D6 · separator #C6C6C8 · text-1 #1C1C1E · text-2 #3C3C43 · text-3 #6C6C70 · accent text #0064D2 · danger #D70015.
Colour reason: neutrals + one accent (system blue = "chosen by you, not yet recorded"); every other vivid colour is real light output.
Type: -apple-system / SF Pro, tabular numbers; SF Mono only for DMX addresses and keycaps. Desktop 11 caption, 12 callout, 13 body, 13 semibold headline, 15 title, 22 large, 28 GO. Volunteer 17/22/28, GO 44.
Spacing: 4 px grid, panel padding 12, section gap 16; desktop rows 24–32, controls 28 tall; touch 44.
Radii: keycap 4, control 6, button/chip 8, panel/sheet 12, lens circle, status pill 999.
Panels separated by 1 px separators, not cards. Shadow only on sheets/popovers: 0 8 24 rgba(0,0,0,.4).
Icons: ~16 hand-drawn 16 px stroke SVGs (lens, link, lock, tap, record, sine, chase, sparkle, strobe, curve). No Lucide.
Identity motif, the Lens: circle with 1 px separator ring, filled with live colour scaled by intensity; 2 px accent outer ring = selected. Lens strip: 19 lenses 6 px each in rig order with 4 px gaps between C | L R | U (3 lenses in grouped mode), shown on every button, executor, cue row and Motion palette to show what it owns; hollow = not owned.
Forbidden: gradients, glow, emoji, left stripes, bento, em dashes in UI copy.

## 6. Canvas layout
120 px between artboards, 240 between rows, section title per row.
Row 1 "Live show": A1, A2, A3 + sticky "Layer stack" bottom to top: Home, Base, Normal (latest wins), High, Programmer, Grand master, Blackout, DMX channel overrides.
Row 2 "Building the service": A4, A5, A8.
Row 3 "Sunday volunteers": A6, A7 + sticky: Volunteer is the default at launch; unlock with 2 s hold or PIN; lock again with ⌘L.
Row 4 "Setup and help": A9 (light), A10, A11.

## 7. Keyboard map (tinykeys, Mod = ⌘)
Show: GO Space · Back ⇧Space · Pause fade ⌥Space · Blackout B · Master ↑ ↓ (⇧↑ Full) · Transition [ ] · Freeze F · Blind K.
Live and executors: Row 1 buttons 1–8 · Row 2 ⇧1–⇧8 · Pages ⌥1–⌥3 · Executors F1–F8 toggle, ⇧F1–⇧F8 flash, ⌥F1–⌥F8 release · Release all except Base ⌘0.
Selection and programmer: click lens select, ⇧click range, ⌘click toggle, drag marquee · Select all ⌘A · Group G then number · Next/prev fixture → ← · Highlight H · Clear ⌫ · Clear everything ⌘⌫ · Record R · Record to next free slot ⌘R · Update active cue U · Save group ⌘G · Undo ⌘Z.
Tempo and app: Tap T · Re-sync downbeat ⇧T · Speed A half/double ⌥- / ⌥= · Workspaces ⌘1–⌘7 · Lock ⌘L · Save show ⌘S · Help ? · Esc closes sheet, else deselects.
Volunteer mode: only Space, ⇧Space, 1–8, B, ↑ ↓.

## 8. Libraries for the real build (vendored ES modules, no build step)
Use: iro.js (colour wheel + kelvin), SortableJS (reorder cues, drag palettes, iPad touch), tinykeys (~650 B, $mod and "g 2" sequences), @floating-ui/dom (popovers, keycap tooltips), bezier-easing (fade curves; editor ~60 lines SVG), native input range for faders.
Skip: React/Vue (no build needed), knob libraries (use faders + scrub fields), Mousetrap (unmaintained), Lucide (generic look), Tailwind (tokens in CSS variables).
