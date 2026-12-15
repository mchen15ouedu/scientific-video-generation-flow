// The parts scenes are drawn from (spec 50), all SVG in canvas pixels, all in the kit's style
// (./style.ts). Parts that move with time take the scene (`useScene`). Anything the parts don't
// cover, a scene draws itself with plain SVG in the same palette and outline.
import React from 'react';
import type {Scene} from './scene';
import {around} from './scene';
import {HAND, INK, PALETTE, SW} from './style';

// Sky and weather.

export const Sky: React.FC<{color?: string}> = ({color = PALETTE.sky}) => (
	<rect x={-4000} y={-4000} width={12000} height={12000} fill={color} />
);

const CLOUD = 'M -110 35 C -150 35 -150 -20 -105 -20 C -100 -65 -35 -75 -15 -40 C 10 -85 90 -70 90 -20 C 135 -25 140 35 100 35 Z';

// A cloud drifting slowly to the right (`drift` pixels a second).
export const Cloud: React.FC<{scene: Scene; x: number; y: number; scale?: number; drift?: number}> = ({
	scene,
	x,
	y,
	scale = 1,
	drift = 10,
}) => (
	<g transform={`translate(${x + scene.t * drift} ${y}) scale(${scale})`}>
		<path d={CLOUD} fill={PALETTE.cloud} stroke={INK} strokeWidth={SW - 1} strokeLinejoin="round" />
	</g>
);

export const Sun: React.FC<{x: number; y: number; r?: number}> = ({x, y, r = 60}) => (
	<g>
		{Array.from({length: 10}, (_, i) => {
			const a = (i / 10) * 2 * Math.PI;
			return (
				<line key={i} x1={x + Math.cos(a) * (r + 18)} y1={y + Math.sin(a) * (r + 18)} x2={x + Math.cos(a) * (r + 44)}
					y2={y + Math.sin(a) * (r + 44)} stroke={INK} strokeWidth={5} strokeLinecap="round" />
			);
		})}
		<circle cx={x} cy={y} r={r} fill={PALETTE.yellow} stroke={INK} strokeWidth={SW - 1} />
	</g>
);

// Water.

// The path of a water surface at height `y` from `x0` to `x1`, its waves moving with time.
export const wavePath = (scene: Scene, y: number, x0: number, x1: number, amp = 7, length = 55) => {
	const phase = scene.frame / 9;
	let d = `M ${x0} ${(y + amp * Math.sin(x0 / length + phase)).toFixed(1)}`;
	for (let x = x0 + 10; x <= x1; x += 10) {
		d += ` L ${x} ${(y + amp * Math.sin(x / length + phase)).toFixed(1)}`;
	}
	return d;
};

// Water from `left` to `right`, its surface at `level`, down to `bottom`, with moving waves and
// an outlined surface.
export const Sea: React.FC<{
	scene: Scene;
	level: number;
	left: number;
	right: number;
	bottom?: number;
	color?: string;
	amp?: number;
	opacity?: number;
}> = ({scene, level, left, right, bottom = 4000, color = PALETTE.sea, amp = 7, opacity = 1}) => (
	<g opacity={opacity}>
		<path d={`${wavePath(scene, level, left, right, amp)} L ${right} ${bottom} L ${left} ${bottom} Z`} fill={color} />
		<path d={wavePath(scene, level, left, right, amp)} fill="none" stroke={INK} strokeWidth={SW} strokeLinecap="round" />
	</g>
);

// Ground.

const wavyTop = (y: number, left: number, right: number, amp: number) => {
	let d = `M ${left} ${y}`;
	let i = 0;
	for (let x = left; x < right; x += 120, i++) {
		d += ` Q ${Math.min(x + 60, right)} ${i % 2 === 0 ? y - amp : y + amp} ${Math.min(x + 120, right)} ${y}`;
	}
	return d;
};

// A cross-section of ground from `left` to `right` with its surface at `top`: grass (if `grass`),
// then soil in layers with wavy edges, down to `bottom`.
export const Ground: React.FC<{
	top: number;
	left: number;
	right: number;
	bottom?: number;
	layers?: number;
	grass?: boolean;
	colors?: string[];
}> = ({top, left, right, bottom = 4000, layers = 3, grass = true, colors = PALETTE.soil}) => {
	const depth = Math.min(bottom, top + 600) - top;
	return (
		<g>
			<rect x={left} y={top} width={right - left} height={bottom - top} fill={colors[0]} />
			{Array.from({length: layers - 1}, (_, k) => {
				const y = top + ((k + 1) * depth) / layers;
				return (
					<path key={k} d={`${wavyTop(y, left, right, 14)} L ${right} ${bottom} L ${left} ${bottom} Z`}
						fill={colors[Math.min(k + 1, colors.length - 1)]} stroke={INK} strokeWidth={4} />
				);
			})}
			{grass ? <rect x={left} y={top} width={right - left} height={30} fill={PALETTE.grass} stroke={INK} strokeWidth={SW} /> : null}
			<rect x={left} y={top} width={right - left} height={bottom - top} fill="none" stroke={INK} strokeWidth={SW} />
		</g>
	);
};

// Buildings.

// A building standing on `base`, `w` wide and `h` tall, with a grid of windows.
export const Building: React.FC<{
	x: number;
	base: number;
	w: number;
	h: number;
	fill?: string;
	windows?: boolean;
	roof?: 'flat' | 'peak' | 'spire';
}> = ({x, base, w, h, fill = PALETTE.buildings[0], windows = true, roof = 'flat'}) => {
	const panes: React.ReactNode[] = [];
	if (windows) {
		const cols = Math.max(1, Math.floor((w - 20) / 34));
		const gap = (w - cols * 18) / (cols + 1);
		for (let y = base - h + 28; y < base - 50; y += 48) {
			for (let c = 0; c < cols; c++) {
				panes.push(
					<rect key={`${y}-${c}`} x={x + gap + c * (18 + gap)} y={y} width={18} height={24} rx={3}
						fill={PALETTE.window} stroke={INK} strokeWidth={3} />,
				);
			}
		}
	}
	return (
		<g>
			{roof === 'peak' ? (
				<path d={`M ${x - 8} ${base - h} L ${x + w / 2} ${base - h - w * 0.45} L ${x + w + 8} ${base - h} Z`}
					fill={PALETTE.red} stroke={INK} strokeWidth={SW - 1} strokeLinejoin="round" />
			) : null}
			{roof === 'spire' ? (
				<path d={`M ${x + w * 0.35} ${base - h} L ${x + w / 2} ${base - h - 90} L ${x + w * 0.65} ${base - h} Z`}
					fill={PALETTE.stone} stroke={INK} strokeWidth={SW - 2} strokeLinejoin="round" />
			) : null}
			<rect x={x} y={base - h} width={w} height={h + 4} fill={fill} stroke={INK} strokeWidth={SW} strokeLinejoin="round" />
			{panes}
		</g>
	);
};

// A row of buildings from `left` to `right` standing on `base`, between `low` and `high` px tall,
// laid out the same way every time for the same `seed`.
export const City: React.FC<{left: number; right: number; base: number; low?: number; high?: number; seed?: number}> = ({
	left,
	right,
	base,
	low = 180,
	high = 400,
	seed = 1,
}) => {
	let r = seed * 9301 + 49297;
	const random = () => {
		r = (r * 9301 + 49297) % 233280;
		return r / 233280;
	};
	const items: React.ReactNode[] = [];
	let x = left;
	let n = 0;
	while (x < right - 60) {
		const w = Math.min(right - x, 85 + random() * 60);
		const h = low + random() * (high - low);
		items.push(<Building key={n} x={x} base={base} w={w} h={h} fill={PALETTE.buildings[n % PALETTE.buildings.length]}
			roof={random() > 0.85 ? 'spire' : 'flat'} />);
		x += w + 12 + random() * 14;
		n += 1;
	}
	return <g>{items}</g>;
};

// People.

export type Mood = 'smile' | 'surprised' | 'worried' | 'thinking' | 'happy';
export type Arms = 'down' | 'up' | 'point-left' | 'point-right' | 'hips' | 'shrug';

// A stick figure, the stand-in for "you": feet on `base` at `x`, about 170 px tall at size 1.
// `jump` lifts it (px), `lean` tilts it about its feet (degrees), `look` turns its eyes.
export const Figure: React.FC<{
	x: number;
	base: number;
	size?: number;
	mood?: Mood;
	arms?: Arms;
	look?: -1 | 0 | 1;
	jump?: number;
	lean?: number;
	color?: string;
}> = ({x, base, size = 1, mood = 'smile', arms = 'down', look = 0, jump = 0, lean = 0, color = PALETTE.white}) => {
	const hip = base - 52;
	const neck = base - 108;
	const head = base - 136;
	const hands: Record<Arms, [number, number, number, number]> = {
		down: [x - 22, base - 62, x + 22, base - 62],
		up: [x - 44, base - 138, x + 44, base - 138], // out wide, clear of the head
		'point-left': [x - 46, base - 100, x + 20, base - 62],
		'point-right': [x - 20, base - 62, x + 46, base - 100],
		hips: [x - 26, base - 70, x + 26, base - 70],
		shrug: [x - 34, base - 104, x + 34, base - 104],
	};
	const [lx, ly, rx, ry] = hands[arms];
	const eye = 4 * look;
	const face: Record<Mood, React.ReactNode> = {
		smile: <path d={`M ${x - 9} ${head + 8} Q ${x + 1} ${head + 16} ${x + 11} ${head + 8}`} stroke={INK} strokeWidth={4} fill="none" strokeLinecap="round" />,
		happy: <path d={`M ${x - 11} ${head + 6} Q ${x + 1} ${head + 22} ${x + 13} ${head + 6} Z`} stroke={INK} strokeWidth={3} fill={INK} strokeLinejoin="round" />,
		surprised: <ellipse cx={x + 3 + eye / 2} cy={head + 12} rx={6} ry={8} fill={INK} />,
		worried: <path d={`M ${x - 9} ${head + 14} Q ${x + 1} ${head + 6} ${x + 11} ${head + 14}`} stroke={INK} strokeWidth={4} fill="none" strokeLinecap="round" />,
		thinking: <line x1={x - 6} y1={head + 12} x2={x + 10} y2={head + 10} stroke={INK} strokeWidth={4} strokeLinecap="round" />,
	};
	return (
		<g transform={`translate(0 ${-jump}) rotate(${lean} ${x} ${base}) ${around(x, base, size)}`}>
			<g stroke={INK} strokeWidth={SW - 1} strokeLinecap="round" fill="none">
				<line x1={x - 16} y1={base} x2={x} y2={hip} />
				<line x1={x + 16} y1={base} x2={x} y2={hip} />
				<line x1={x} y1={hip} x2={x} y2={neck} />
				<line x1={x} y1={neck + 16} x2={lx} y2={ly} />
				<line x1={x} y1={neck + 16} x2={rx} y2={ry} />
			</g>
			<circle cx={x} cy={head} r={28} fill={color} stroke={INK} strokeWidth={SW - 1} />
			<circle cx={x - 6 + eye} cy={head - 6} r={4} fill={INK} />
			<circle cx={x + 10 + eye} cy={head - 6} r={4} fill={INK} />
			{mood === 'worried' ? (
				<g stroke={INK} strokeWidth={3} strokeLinecap="round">
					<line x1={x - 13 + eye} y1={head - 13} x2={x - 3 + eye} y2={head - 19} />
					<line x1={x + 17 + eye} y1={head - 13} x2={x + 7 + eye} y2={head - 19} />
				</g>
			) : null}
			{face[mood]}
		</g>
	);
};

// Pointing things out.

export type Direction = 'up' | 'down' | 'left' | 'right';

// A fat arrow whose tail is at (x, y), `length` px long, pointing `direction`, grown to `grow`
// (0 to 1, from the tail). `glow` (0 to 1) rings it in yellow to say "this one".
export const Arrow: React.FC<{
	x: number;
	y: number;
	length: number;
	direction: Direction;
	grow?: number;
	color?: string;
	width?: number;
	glow?: number;
}> = ({x, y, length, direction, grow = 1, color = PALETTE.blue, width = 60, glow = 0}) => {
	const L = Math.max(0, length * grow);
	if (L < 2) {
		return null;
	}
	const head = Math.min(L, width * 1.3);
	const shaft = width / 2;
	const wide = width * 1.07;
	// drawn pointing right from (0, 0), then turned
	const d = `M 0 ${-shaft} L ${L - head} ${-shaft} L ${L - head} ${-wide} L ${L} 0 L ${L - head} ${wide} L ${L - head} ${shaft} L 0 ${shaft} Z`;
	const turn = {right: 0, down: 90, left: 180, up: -90}[direction];
	return (
		<g transform={`translate(${x} ${y}) rotate(${turn})`}>
			{glow > 0 ? <path d={d} fill="none" stroke={PALETTE.yellow} strokeWidth={30} strokeLinejoin="round" opacity={glow} /> : null}
			<path d={d} fill={color} stroke={INK} strokeWidth={SW} strokeLinejoin="round" />
		</g>
	);
};

// A hand-lettered label with a white edge, readable over anything.
export const Label: React.FC<{
	x: number;
	y: number;
	size?: number;
	color?: string;
	anchor?: 'start' | 'middle' | 'end';
	children: React.ReactNode;
}> = ({x, y, size = 64, color = INK, anchor = 'middle', children}) => (
	<text x={x} y={y} fontFamily={HAND} fontSize={size} fill={color} textAnchor={anchor} stroke={PALETTE.white}
		strokeWidth={size / 7} paintOrder="stroke" strokeLinejoin="round">
		{children}
	</text>
);

// A white card with rounded corners centred on (x, y).
export const Card: React.FC<{x: number; y: number; w: number; h: number; fill?: string; children?: React.ReactNode}> = ({
	x,
	y,
	w,
	h,
	fill = PALETTE.white,
	children,
}) => (
	<g>
		<rect x={x - w / 2} y={y - h / 2} width={w} height={h} rx={Math.min(26, h / 3)} fill={fill} stroke={INK} strokeWidth={SW - 2} />
		{children}
	</g>
);

// A short note on a card, centred on (x, y), sized to its text.
export const Tag: React.FC<{x: number; y: number; text: string; size?: number; color?: string}> = ({
	x,
	y,
	text,
	size = 50,
	color = INK,
}) => {
	const w = text.length * size * 0.5 + size * 1.2;
	const h = size * 1.6;
	return (
		<Card x={x} y={y} w={w} h={h}>
			<text x={x} y={y + size * 0.34} fontFamily={HAND} fontSize={size} fill={color} textAnchor="middle">
				{text}
			</text>
		</Card>
	);
};

// A number counting from `from` to `to` over `dur` seconds from `start`, as a label.
export const Counter: React.FC<{
	scene: Scene;
	x: number;
	y: number;
	from: number;
	to: number;
	start: number;
	dur: number;
	size?: number;
	color?: string;
	format?: (n: number) => string;
}> = ({scene, x, y, from, to, start, dur, size = 90, color = INK, format = (n) => Math.round(n).toLocaleString('en-US')}) => (
	<Label x={x} y={y} size={size} color={color}>
		{format(from + (to - from) * scene.ease(start, dur))}
	</Label>
);

// Scales its children in on a spring about (x, y) at `at` seconds, and out again at `out`.
export const Pop: React.FC<{scene: Scene; at: number; x: number; y: number; out?: number; children: React.ReactNode}> = ({
	scene,
	at,
	x,
	y,
	out,
	children,
}) => {
	const s = scene.pop(at) * (out === undefined ? 1 : 1 - scene.pop(out, 14));
	return s <= 0.001 ? null : <g transform={around(x, y, s)}>{children}</g>;
};

// "!" over someone's head.
export const Bang: React.FC<{x: number; y: number; size?: number}> = ({x, y, size = 96}) => (
	<Label x={x} y={y} size={size}>
		!
	</Label>
);

// A big "?" in a colour.
export const Question: React.FC<{x: number; y: number; size?: number; color?: string}> = ({x, y, size = 200, color = PALETTE.orange}) => (
	<Label x={x} y={y} size={size} color={color}>
		?
	</Label>
);

// A starburst ("pow"), `r` px across its points.
export const Burst: React.FC<{x: number; y: number; r?: number; color?: string; points?: number}> = ({
	x,
	y,
	r = 70,
	color = PALETTE.yellow,
	points = 10,
}) => {
	let d = '';
	for (let i = 0; i < points * 2; i++) {
		const a = (i / (points * 2)) * 2 * Math.PI - Math.PI / 2;
		const k = i % 2 === 0 ? r : r * 0.55;
		d += `${i === 0 ? 'M' : 'L'} ${(x + Math.cos(a) * k).toFixed(1)} ${(y + Math.sin(a) * k).toFixed(1)} `;
	}
	return <path d={`${d}Z`} fill={color} stroke={INK} strokeWidth={SW - 2} strokeLinejoin="round" />;
};

// A puff of smoke or spray, `r` px across.
export const Puff: React.FC<{x: number; y: number; r?: number; color?: string}> = ({x, y, r = 80, color = PALETTE.paper}) => (
	<g>
		{[
			[-0.55, 0.1, 0.55],
			[0, -0.25, 0.7],
			[0.55, 0.05, 0.6],
			[0.1, 0.3, 0.6],
		].map(([dx, dy, k], i) => (
			<circle key={i} cx={x + dx * r} cy={y + dy * r} r={k * r} fill={color} stroke={INK} strokeWidth={SW - 2} />
		))}
	</g>
);

// "Not to scale", small, for a diagram that stretches sizes (the channel's honesty rule).
export const NotToScale: React.FC<{x: number; y: number; anchor?: 'start' | 'middle' | 'end'}> = ({x, y, anchor = 'end'}) => (
	<Label x={x} y={y} size={34} anchor={anchor}>
		not to scale
	</Label>
);
