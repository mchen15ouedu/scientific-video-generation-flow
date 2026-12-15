# Writing a scene

A scene is one Shot of a video drawn and animated in code: a flat cartoon in one
look, moving on the narrator's words (spec 50). The look is a simple explainer
cartoon: thick dark outlines, soft pastel fills, a hand-lettered font, stick
figures, plain shapes for land, sea, sky and buildings, and very little text. It is
never stock footage, never photo-real, and never a wall of words.

`python -m media_pipeline scenes plan P###` lists every Shot to draw, with:

- its **direction** (what the script says the Shot shows) and its **lines** (what
  is said over it),
- its **seconds** on screen in the Master, and its **words**, each timed in
  seconds from the Shot's start,
- its **layouts**: always `16:9` (1920x1080); `9:16` (1080x1920) too when the Shot
  is in a Short. One scene draws both, laid out natively for each canvas, never
  cropped (ADR 0002).

Write it to the `file` the plan gives (`content/productions/P###/scenes/<shot>.tsx`),
then run `scenes check P###`. It type-checks every scene, renders 3 stills of
each on every canvas it needs, and fails on a scene that doesn't render or draws
nothing. Look at the stills before you call a scene done.

## The file

```tsx
import React from 'react';
import {Arrow, Figure, Ground, Label, PALETTE, Pop, Sea, type SceneProps, Stage, useScene} from '../../kit';

const MyScene: React.FC<SceneProps> = (props) => {
	const s = useScene(props);
	const {W, H, portrait} = s;
	const sinking = s.at('sinking', 2.0); // when the narrator says "sinking", else 2.0 s in
	return (
		<Stage scene={s}>
			...
		</Stage>
	);
};

export default MyScene;
```

- Import only from `'../../kit'` (the path once installed), `react`, `remotion`
  and `@remotion/*`. Export the scene as the default.
- Draw everything as SVG inside `<Stage>`, in pixels of the canvas: `W` and `H`
  are its size, `portrait` says which canvas this is.
- The scene's clock starts when the Shot comes on screen (`s.t`, in seconds).
- Use no randomness that changes between frames, and no `Math.random()`: every
  frame must render the same way every time. `City` takes a `seed`.

## Timing on words

Every change happens on a spoken word, so the picture says what the voice says at
the moment it says it.

- `s.at('word', fallback)` is when the word is said (seconds from the Shot's
  start); a phrase works too (`s.at('land sinking', 5.6)`), and `nth` picks a
  later time it is said (`s.at('about', 7.3, 2)`). Use the words the plan lists,
  as written in the script (numbers too: `s.at('1.6')`); case and punctuation
  don't matter.
- A word not said in the Shot never comes (`NEVER`, far past the Shot's end): when
  a sentence is cut to fit the Master or a Short, its words leave the Shot, and
  whatever they would have brought on stays off screen. So tie each thing to a
  word of the line that says it, never to a time or to another line's word, and
  make each beat stand on its own: the scene must still read with any one line
  gone. `fallback` is used only when a Shot has no words at all (the Studio's
  sample); give the word's `start` from the plan.
- A misspelled word never comes either: if a beat is missing from your stills,
  check its word against the plan.
- `s.end('word')` is when that word ends.
- `s.pop(t)`: 0 to 1 with an overshoot from `t`: things popping in. Wrap a part in
  `<Pop scene={s} at={t} out={t2} x y>` to scale it in at `t` and out at `t2`.
- `s.ease(t, dur)`: 0 to 1 smoothly: things moving, water rising.
- `s.settle(t)`: 0 to 1 with a wobble: ground dropping, things landing.
- `s.bump(t, dur)`: 0 to 1 to 0: a jump, a pulse, a nudge.
- `s.during(t, until)`: 1 while showing.
- `drawOn(p)`: spread on a path to draw its outline on as `p` goes 0 to 1
  (`<path d={coast} fill="none" stroke={INK} strokeWidth={SW} {...drawOn(s.ease(t, 1.5))} />`):
  a line being drawn, a coastline sketched, a crack spreading.

Bring a thing in a beat (about 0.1 s) before its word, never long after.

## Layout

- **16:9**: use the whole frame; keep text inside `s.safe` (a margin of 4 to 6%).
- **9:16**: a Short's captions sit around 66% down, and the phone puts its header
  over the top 10%, its buttons over the right edge from 40% to 85% and the
  channel line over the bottom 20%. Put labels, numbers and the things the
  narration points at between `s.safe.top` and `s.safe.bottom` (11% to 56% down),
  left of `s.safe.right`. Ground, sea and sky may run on behind the captions.
- `Stage` pushes the camera in slowly (`push`, about `focus`): leave a margin, or
  pin a note with `fixed` (it doesn't move).
- The worked example, `remotion/src/scenes/sample.tsx`, lays out both canvases
  from the same parts. Read it first.

## The parts

From `./style.ts`: `INK` (every outline and label), `SW` (the outline weight, 7),
`PALETTE` (sky, sea, grass, soil layers, building fronts, and the strong colours
for what the narration points at: blue, orange, red, green, yellow, purple),
`HAND` (the hand-lettered font).

From `./parts.tsx`:

| Part | Draws |
|---|---|
| `Sky`, `Sun`, `Cloud` | sky, a sun, a cloud drifting |
| `Sea` | water with moving waves and an outlined surface, between `left` and `right` at `level` |
| `wavePath` | the path of a moving water surface, for water you shape yourself |
| `Ground` | a cross-section of ground in soil layers, grass on top |
| `Building`, `City` | one building with windows (flat, peaked or spired roof); a row of them |
| `Figure` | the stick figure that stands for "you": `mood` (smile, happy, surprised, worried, thinking), `arms` (down, up, point-left, point-right, hips, shrug), `look`, `jump`, `lean` |
| `Arrow` | a fat arrow growing from its tail (`grow` 0 to 1), with an optional yellow `glow` |
| `Label`, `Tag`, `Card` | hand-lettered words with a white edge; a short note on a card; a card |
| `Counter` | a number counting up as it is said |
| `Pop` | scales its children in (and out) on a spring |
| `Bang`, `Question`, `Burst`, `Puff` | "!", a big "?", a starburst, a puff of smoke or spray |
| `NotToScale` | the small "not to scale" note |

Anything else, draw yourself with plain SVG (`path`, `rect`, `circle`, `ellipse`,
`polygon`) in the same look: fill from `PALETTE`, outline `INK` at `SW` (3 to 4
for detail inside a shape), round joins and caps.

## What a good scene does

- **One idea, shown.** The Shot's direction says what; the narration says when.
  Show the thing being said (a canal filling, a wall rising, a gauge climbing), not
  the words. Draw places as simple shapes: an outline of an island, a row of
  buildings, a cross-section.
- **Something always moving.** Something changes at least every 2 to 3 seconds,
  each change on a word, and the waves and clouds keep drifting between.
- **Few words on screen.** At most a short label or two at a time (6 words or
  fewer), and a number only when it is said. Labels name things; they don't
  repeat the sentence. The captions in a Short already carry the words.
- **Honest.** Draw only what the line and its Sources say: no invented numbers,
  dates or places. When a drawing stretches sizes (a 1.6 mm rise drawn as 56 px),
  say so with `NotToScale`. A map-like shape is a sketch, not a map: label it as a
  sketch if it could be read as exact.
- **The figure** stands for the viewer: surprised at a Reveal, worried at a risk,
  thinking at a question. It is never the narrator.
- **Variety.** Shots next to each other differ in what they show and how they
  move (a cross-section, then a top-down sketch, then a close-up), while
  keeping the one look.
- **The Shot's length.** A scene must hold up from 0 to its `seconds`; the last
  state stays on screen until the Shot ends.
