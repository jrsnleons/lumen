# Lumen UI spec (planned by Opus 5.5)

## 1. Tokens
Dark (default): bg #0E0E10 · surface-1 #1C1C1E (cards, bars) · surface-2 #2C2C2E (tiles, inputs, slider tracks) · surface-3 #3A3A3C (selected row, hover, segmented thumb) · separator #38383A · text-1 #F5F5F7 · text-2 #AEAEB2 · text-3 #8E8E93 · ring #F5F5F7 (active look, focus 2px) · go #30D158 fill with #000 text (GO only) · danger #FF453A (Blackout, stuck adapter) · warn #FFD60A (Practice dot) · ok #30D158 (Live dot). Only the lights' colours and these four statuses are vivid. No blue accent; selected segment = surface-3 thumb + text-1.

Light (Setup artboard only): bg #F2F2F7, surface-1 #FFFFFF, surface-2 #E5E5EA, surface-3 #D1D1D6, separator #C6C6C8, text-1 #1C1C1E, text-2 #3C3C43, text-3 #6C6C70, danger #D70015, ok #248A3D, warn #A05A00.

Type: -apple-system, "SF Pro Text", "SF Pro Display", system-ui. Mono: "SF Mono", ui-monospace (values, addresses, keycaps). Large Title 34/41 bold · Title 2 22/28 semibold · Headline 17/22 semibold · Body 15/20 · Callout 14/19 · Footnote 13/18 · Caption 12/16 medium · GO 44/48 bold · fader value 13 mono.

Spacing 4/8/12/16/24/32/48; page padding 24. Radii: keycap 6, input/button 10, card 16, look tile 18, sheet 22, pill 999. Control Center sliders 56 tall radius 16, fill text-1 at 90% (Manual tab: group's colour). Keycap: min 22×22, surface-3, 1px separator border, Caption mono, text-2. Targets ≥ 44×44.

## 2. Shared chrome (every 1440×900 screen)
Top bar (y 0–52, surface-1, bottom separator):
- Left: "Lumen" Headline + "LWNRA" Caption text-3.
- Centre: segmented tabs 36 tall: Show · Manual · Effects · Faders · Follow screen · Setup (⌘1–⌘6 in tooltip only).
- Right: activity chips when relevant ("Colour wave running · E", "Manual: 1 group · 0"); status pill 32 tall with 8px dot + Footnote: "Live · USB adapter" (ok) / "Practice · lights not changing" (warn) / "Adapter not responding" (danger) / "Phoenix console in control" (text-3); mode button 44 tall: lock-open glyph + "Operator" (Volunteer: lock + "Volunteer"); "?" round button 44.

Bottom dock (y 812–900, surface-1, top separator), left→right:
1. "Transition" Caption over segmented Snap | 0.5 s | 1 s | 2 s | 5 s, stepper pill "Custom 8 s", keycaps "[ ]".
2. "Curve" over segmented Linear | Smooth | Snap at end.
3. Master slider 280×44, label inside "Master 85%", keycaps "↑ ↓".
4. Button "Release manual" + keycap "0".
5. Blackout 132×56: danger outline + "Blackout", keycap "B", Caption below "Fade 1 s out · 1 s in". (Active: danger fill, black text "Blackout on".)

## 3. Artboards

A1 Show (Operator) 1440×900 dark. Worship cue running, Warm Worship active, next waits for GO.
- Left (x 24–904): "Looks" Title 2 + Footnote "Press 1–9" right. 4×3 grid of 200×132 tiles, gap 16. Tile: three solid rounded bars 56×36 gap 6 labelled C / S / F (Caption), name Headline, bottom row keycap left + fade time right.
  1 Warm Worship #FFB15C/#FF8C42/#FFD9A8 2 s — ACTIVE: 2px ring + "On" pill
  2 Cool White #F2F5FF/#DCE6FF/#C9D8FF 2 s
  3 Chill #4A6CFF/#7B5CFF/#2FB8C9 3 s
  4 Sunset #FF7A3D/#FF4F6D/#B24DFF 3 s
  5 Party #FF2D55/#2DD4FF/#B6FF3B 0.5 s, sub-caption "+ Rainbow"
  6 Red Alert #FF2A1F/#FF2A1F/#8A0000 Snap
  7 Focus / Preaching #FFF4E0/#3A2A1A/#1A1A40 5 s
  8 Altar Call #8F7CFF/#FFB15C/#3B2BFF 5 s
  9 "+" Save current as look, keycap ⌘S (plain surface-2 tile)
- Below: "Stage" Headline, card 856×196 front-view schematic, lights as filled circles in live colour on surface-2: truss row of 8 circles (24px) "Centre truss"; 3 left + 3 right circles "Sides"; bottom row of 5 pills 48×16 "Floor".
- Right (x 928–1416) full-height card: "Run sheet" Title 2 + "Sunday 9:00" menu. Rows 64 tall (number, name Headline, look + trigger Footnote text-2):
  1 Walk-in — Chill · Auto after 5:00 (done, text-3)
  2 Worship — Warm Worship · Wait for GO (current: surface-3 fill, "Now" pill)
  3 Preaching — Focus / Preaching · Wait for GO ("Next" pill)
  4 Altar Call — Altar Call · Wait for GO
  5 Dismissal — Cool White · Wait for GO
  Callout text-2: "Next: press GO when the pastor walks up." GO button 440×112 radius 18, "GO", sub-line "Preaching · 5 s fade", Space keycap bottom-right. Below: Back 440×52 with keycap "⌫".

A2 Volunteer mode (Mac) 1440×900 dark. Same state, locked.
- Top bar: "Lumen", status pill, mode button "Volunteer" with Caption "Hold 2 s to unlock". No tabs, no chips.
- Left (x 24–856): "Looks", 8 tiles 4×2 at 196×168, names Title 2, Warm Worship active, no save tile.
- Right (x 880–1416): Run sheet, rows 72 tall; note "Press GO when the pastor walks up."; GO 536×160; Back 536×56.
- Dock: Transition chips only, Master, Blackout (no Curve, Custom, Release).
- Footer line above dock, Footnote text-3 centred: "Lights doing something odd? Press Blackout, then pick a look."
- Mode rules (for canvas note): Volunteer is the default on launch; shows only Looks, Run sheet, GO/Back, Transition, Master, Blackout; keys 1–8, Space, ⌫, B, ↑/↓ work, others do nothing; unlock by holding the mode button 2 s (progress ring) or click → 4-digit PIN; Operator re-locks with ⌘L or the button.

A3 Volunteer on iPad 1180×820 dark. Walk-in running with auto-follow countdown.
- Top 64: "Lumen", status pill, "Volunteer" lock.
- Upper half: Run sheet; Walk-in current with pill "Worship in 0:12"; GO 1132×128 "GO" / "Worship now · 2 s fade"; Back to the left 160×128.
- Lower half: Looks 4×2 tiles 271×150, Chill active.
- Bottom 88: Transition chips, Master slider 360, Blackout 160×64. No keycaps (touch).

A4 Manual 1440×900 dark. One group overridden.
- Header: "Manual" Large Title; Footnote "Changes here override the look until you release."; right: "Release all" + keycap "0".
- Three group cards 448 wide gap 16. Each: header (name, Caption par count + address, On toggle), Brightness slider 56 tall filled with group colour "Brightness 80%", swatch row of 8 circles 44 (Warm, Amber, Red, Magenta, Blue, Cyan, Green, White), "Colour wheel" button, "Advanced" disclosure, Caption "Flash: F 1" (F 2, F 3).
  - Centre truss · "8 pars · address 1": disclosure "Show 8 pars" expanded to chips C1–C8 (44, colour dots, disabled); note "These pars share one address, so they change together. Give each par its own address in Setup to control them one by one."
  - Side pars · "3 left + 3 right · address 17": badge "Manual" + "Release"; colour wheel open (200px); Advanced open: R/G/B sliders 0–255 with numeric fields 255/140/66, greyed "W: no white channel", hex field "#FF8C42", "Fade" segmented Global (2 s) | Custom with field "1.0 s", toggle "Hold: keep this when looks change".
  - Floor uplights · "5 wall washes · address 33": normal.

A5 Effects 1440×900 dark. Colour wave running.
- Top row 5 tiles 264×120: Rainbow; Breathe ("Slow pulse"); Colour wave (active ring, "Running"); Chase; Strobe (badge "Asks first", Caption "Max 10 flashes/s").
- Settings card "Colour wave": "Lights" multi-toggle Centre/Sides/Floor (all on); Speed slider "Slow … Fast" value "18 per minute"; "Delay between groups" "0.4 s"; "Smoothness" "70%"; "Colours" four swatches #FFB15C #FF4F6D #7B5CFF #2FB8C9 + "+" slot; "Tempo" field "72 BPM", "Tap" + keycap T + four beat dots (two lit), toggle "Follow tempo"; right-aligned "Stop effect" + keycap E.

A6 Faders 1440×900 dark. Two faders held, specials locked.
- Toolbar: segmented "Show values: % | 0–255" (0–255 selected); toggle "Unlock strobe & program" + Caption "These can black out or flash the lights."; "Release all" + keycap 0.
- Fader strips 52 wide gap 6, track 440 tall radius 12; channel number on top, mono value, label under, 44×28 "Release".
- Sections: "Centre truss · 1–7" Dim Red Green Blue White Strobe Program; "Side pars · 17–22" Dim Red Green Blue "Ch 5 ?" "Strobe / off"; "Floor · 33–39" Dim Red Green Blue White Strobe Program.
- Strobe/Program/"Strobe / off": lock glyph, track 40% opacity. Side Red 204 and Side Green 140: white dot + "Held".
- Far right: "Grand master" fader 96 wide "85%".

A7 Follow screen 1440×900 dark.
- Left column 520: toggle "Follow screen" on; source popup "LWNRA-PROPRESENTER (Output 1)"; "Read" segmented Whole screen | Zones (Zones); "Response speed" "Calm … Quick" "1.5 s"; "Colour strength" "60%"; toggles "Ignore white text" on, "Ignore black" on; "Brightness" segmented Fixed | Follow screen (Fixed) + slider "80%".
- Right: preview 800×450 mock slide (flat dark-blue area + white lyric lines); dashed 1px zone outlines labelled Left → Sides, Centre → Centre truss, Right → Sides, Bottom strip → Floor. Under it a row per zone with sampled swatch (#2B3F8C, #3A5BD9, #24306B, #121A40). Note: "Left and right are averaged until the side pars have their own addresses."

A8 Setup 1440×900 LIGHT theme. Adapter stuck (status pill "Adapter not responding").
- Sidebar 260 (Settings style): Lights & output (selected), Show defaults, Keyboard, Follow screen, Modes & PIN, Backups.
- Pane "Lights & output":
  - "Output" danger-tinted card (1px danger border, no left bar): "The USB adapter stopped responding." / "Unplug the USB adapter for 10 seconds, then plug it back in. Lumen will reconnect by itself." Buttons "Try again", "Use practice mode". Mono Caption "Generic USB DMX (FTDI) · /dev/cu.usbserial-10 · last frame 14 s ago".
  - "Send to" segmented Real lights | Practice (lights don't change).
  - Note: "Only one controller can drive the lights. Turn off the Phoenix ST or unplug its DMX cable before using Lumen."
  - "Fixtures": "Address plan" segmented Groups (today) | Individual pars. Table Name / Type / Address / Channels / Pars / Flash button:
    Centre truss · LED Par 7ch · 1 · 1–7 · 8
    Side pars · LED Par 6ch · 17 · 17–22 · 6
    Floor uplights · LED Par 7ch · 33 · 33–39 · 5
    Caption "Individual pars uses Centre 1–8, Side L1–L3 / R1–R3, Floor 1–5. Set each par's own display to match."
  - "Keyboard" preview rows: "GO · Space · Change", "Blackout · B · Change", "Next look key · 1–9 · Change"; link "Customise all shortcuts…".

A9 Shortcuts overlay 1440×900. A1 underneath with 60% black scrim; panel 880×620 centred, surface-2, radius 22, title "Keyboard shortcuts", three columns (label left, keycaps right):
- Running the service: GO Space · Back ⌫ · Blackout B · Master up / down ↑ ↓ · Transition shorter / longer [ ]
- Looks & manual: Looks 1–9 · Release manual 0 · Save current as look ⌘S · Flash Centre / Sides / Floor F 1 · F 2 · F 3
- Effects & app: Stop effect E · Tap tempo T · Switch tab ⌘1–⌘6 · Lock to Volunteer ⌘L · This help ?
Footer: "Change shortcuts in Setup → Keyboard. Press ? or Esc to close."

A10 Dialogs 1440×900 dark: bg + three sheets 420 wide, surface-2, radius 22, side by side:
1. "Unlock Operator mode" / "Enter the 4-digit PIN, or hold the lock button for 2 seconds." Four PIN dots (two filled), 3×4 keypad keys 64, "Cancel".
2. "Start strobe?" / "Strobe can trigger seizures in people with photosensitive epilepsy. Lumen limits it to 10 flashes per second. Check with the service leader first." Buttons "Cancel" (default), "Start strobe" (danger text).
3. "Save current as look": name field "Youth Night", captured C/S/F bars, "Key" picker 9, "Fade" segmented Global (2 s) | Custom, toggle "Include running effect", "Cancel", "Save ⌘S".

## 4. Canvas
Gap 120 between artboards, 240 between rows. Section titles (canvas notes, title1) above each row:
- Row 1 "Running a service": A1, A2, A3
- Row 2 "Full control": A4, A5, A6
- Row 3 "Setup and help": A7, A8 (light theme), A9, A10
Add a sticky note explaining Volunteer vs Operator mode rules (from A2).

## 5. Consistency
- Top bar (52) and dock (88) identical on A1, A4–A7; A2/A3 reduced, same order and styling.
- Status pill same place everywhere; Live except A8 ("Adapter not responding").
- Warm Worship colours are the live state on A1, A2, A4, A6; stage swatches match.
- One keycap style; each control shows its shortcut beside it.
- No gradients, emoji, left-border cards; only shadow 0 8 24 rgba(0,0,0,.4) on sheets/overlay.
