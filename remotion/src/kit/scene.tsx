// What a scene is given, and the timing tools it moves with (spec 50).
//
// A scene is one Shot drawn and animated: a React component taking SceneProps and drawing SVG
// inside <Stage>. Its canvas is the composition's own size, 1920x1080 for the Master and
// 1080x1920 for a Short, so a scene lays itself out from `W`, `H` and `portrait` (ADR 0002:
// natively in each, never cropped). Its clock starts when the Shot comes on screen.
//
// Things move on the spoken words: `at('twist')` is when the narration says "twist" in this
// Shot, so a re-recorded Narration moves the animation with it.
import React from 'react';
import {AbsoluteFill, Easing, interpolate, spring, useCurrentFrame, useVideoConfig} from 'remotion';
import {PALETTE} from './style';

export type SceneWord = {text: string; start: number; end: number}; // seconds into the Shot
export type SceneProps = {seconds: number; words: SceneWord[]};
export type SceneComponent = React.FC<SceneProps>;

const clamp = {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'} as const;
// When a word not said in the Shot comes: far past any Shot's end, so its beat never shows.
export const NEVER = 1e6;
const plain = (text: string) => text.toLowerCase().replace(/[^a-z0-9]+/g, '');

export const useScene = ({seconds, words}: SceneProps) => {
	const frame = useCurrentFrame();
	const {fps, width, height} = useVideoConfig();
	const t = frame / fps;
	const toFrame = (s: number) => Math.round(s * fps);

	// When the narration says `word` (its `nth` time in this Shot), in seconds into the Shot; a
	// phrase ("land sinking") is found word by word. A word not said in this Shot never comes
	// (NEVER): its line was cut to fit, so what it shows stays off screen. Only a Shot with no
	// words at all (the Studio's sample) uses `fallback` (seconds), else the Shot's start.
	const at = (word: string | number, fallback?: number, nth = 1): number => {
		if (typeof word === 'number') {
			return word;
		}
		if (words.length === 0) {
			return fallback ?? 0;
		}
		const wanted = word.split(/\s+/).map(plain).filter(Boolean);
		let seen = 0;
		for (let i = 0; i + wanted.length <= words.length; i++) {
			if (wanted.every((w, k) => plain(words[i + k].text) === w)) {
				seen += 1;
				if (seen === nth) {
					return words[i].start;
				}
			}
		}
		return NEVER;
	};
	// When that word ends (NEVER for a word not said; `fallback` in a Shot with no words).
	const end = (word: string, fallback?: number, nth = 1): number => {
		if (words.length === 0) {
			return fallback ?? seconds;
		}
		const start = at(word, undefined, nth);
		const found = words.find((w) => w.start === start);
		return found ? found.end : start;
	};
	// 0 -> 1 with a little overshoot, starting at `s` seconds: things popping in.
	const pop = (s: number, damping = 11) =>
		spring({frame: frame - toFrame(s), fps, config: {damping, stiffness: 170, mass: 0.8}});
	// 0 -> 1 smoothly from `s` over `dur` seconds: things moving.
	const ease = (s: number, dur: number) =>
		interpolate(frame, [toFrame(s), toFrame(s + dur)], [0, 1], {...clamp, easing: Easing.inOut(Easing.cubic)});
	// 0 -> 1 -> 0 over `dur` seconds from `s`: a nudge or a pulse.
	const bump = (s: number, dur = 0.6) => {
		const p = (t - s) / dur;
		return p > 0 && p < 1 ? Math.sin(Math.PI * p) : 0;
	};
	// A settle on a spring, 0 -> 1 with a wobble, from `s`: ground sinking, things landing.
	const settle = (s: number) => spring({frame: frame - toFrame(s), fps, config: {damping: 8, stiffness: 55, mass: 1}});
	// 1 from `s` until `until` (if given), else 0: something showing for a while.
	const during = (s: number, until = Infinity) => (t >= s && t < until ? 1 : 0);
	// Where text and the things the narration points at may go, in px. In 9:16 the Short's captions
	// sit around 66% down, and the phone puts its header over the top 10%, its buttons over the
	// right edge from 40% to 85% and the channel line over the bottom 20%: keep labels and key
	// shapes between `top` and `bottom`; ground, sea and sky may run behind the captions.
	const portrait = height > width;
	const safe = portrait
		? {top: 0.11 * height, bottom: 0.56 * height, left: 0.05 * width, right: 0.85 * width}
		: {top: 0.06 * height, bottom: 0.94 * height, left: 0.04 * width, right: 0.96 * width};
	return {
		frame,
		fps,
		t,
		seconds,
		words,
		W: width,
		H: height,
		portrait,
		safe,
		at,
		end,
		pop,
		ease,
		bump,
		settle,
		during,
	};
};

export type Scene = ReturnType<typeof useScene>;

// Props that draw a path's outline on along its length as `p` goes 0 -> 1 (a line being drawn,
// a coastline sketched, a crack spreading): <path d={...} {...drawOn(s.ease(t, 1.2))} />.
export const drawOn = (p: number) => ({
	pathLength: 1,
	strokeDasharray: 1,
	strokeDashoffset: 1 - Math.max(0, Math.min(1, p)),
});

// A transform that scales a group by `s` about the point (x, y).
export const around = (x: number, y: number, s: number) => `translate(${x} ${y}) scale(${s}) translate(${-x} ${-y})`;

// The scene's canvas: an SVG the size of the composition, the scene fading in over its first
// frames and the camera pushing in slowly (`zoom` from 1 to `push` over the Shot, about `focus`).
// `fixed` is drawn over it all without the push: notes pinned to the frame, such as NotToScale.
export const Stage: React.FC<{
	scene: Scene;
	background?: string;
	push?: number;
	focus?: [number, number];
	fixed?: React.ReactNode;
	children: React.ReactNode;
}> = ({scene, background = PALETTE.sky, push = 1.05, focus, fixed, children}) => {
	const {frame, seconds, fps, W, H} = scene;
	const [fx, fy] = focus ?? [W / 2, H / 2];
	const zoom = interpolate(frame, [0, Math.max(1, seconds * fps)], [1, push], clamp);
	const fade = interpolate(frame, [0, 6], [0, 1], clamp);
	return (
		<AbsoluteFill style={{backgroundColor: background, opacity: fade}}>
			<svg viewBox={`0 0 ${W} ${H}`} width="100%" height="100%">
				<rect x={-W} y={-H} width={3 * W} height={3 * H} fill={background} />
				<g transform={around(fx, fy, zoom)}>{children}</g>
				{fixed}
			</svg>
		</AbsoluteFill>
	);
};
