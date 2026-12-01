// A Segment's title card in the brand style: a small label above the title, and the
// style's motif (a rule under the title, faint contours behind it). It reads the canvas
// size, so the same card lays itself out in 16:9 or 9:16 (ADR 0002).
import React from 'react';
import {AbsoluteFill, interpolate, useCurrentFrame, useVideoConfig} from 'remotion';
import {fontFamily} from './fonts';
import type {Box, TitleCardStyle} from './timeline';

const clamp = {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'} as const;
const AVERAGE_CHAR_WIDTH = 0.55; // of the font size, for fitting a long title into its box

// The motif rules as drawn on the 1280x720 thumbnails (brand/samples), in relative path
// commands from their start; `top` is how far the path reaches above its start. `unit` scales them.
const RULES = {
	waterline: {path: 'q22 -14 44 0 t44 0 t44 0 t44 0 t44 0 t44 0 t44 0 t44 0', width: 352, top: 14, height: 14, stroke: 8},
	meander: {path: 'c54 -24 84 28 144 6 s90 -30 140 -4 s90 26 150 -8', width: 434, top: 30, height: 58, stroke: 7},
};
const CONTOURS = [
	[70, 40],
	[140, 85],
	[215, 135],
	[295, 190],
	[380, 250],
	[470, 315],
	[565, 385],
];

const place = (box: Box, width: number, height: number): React.CSSProperties => ({
	position: 'absolute',
	left: box.x * width,
	top: box.y * height,
	width: box.w * width,
	height: box.h * height,
});

const fitTitle = (text: string, size: number, lineHeight: number, box: {w: number; h: number}) => {
	let fitted = size;
	const tooTall = (s: number) => {
		const perLine = Math.max(1, Math.floor(box.w / (s * AVERAGE_CHAR_WIDTH)));
		return Math.ceil(text.length / perLine) * s * lineHeight > box.h;
	};
	while (tooTall(fitted) && fitted > size * 0.5) {
		fitted *= 0.95;
	}
	return fitted;
};

const Rule: React.FC<{style: TitleCardStyle; unit: number; progress: number; align: string}> = ({
	style,
	unit,
	progress,
	align,
}) => {
	if (style.rule === 'none') {
		return null;
	}
	const size = RULES[style.rule];
	const pad = size.stroke;
	const length = size.width * 1.6; // longer than the path, so the draw-on starts hidden
	return (
		<svg
			width={(size.width + 2 * pad) * unit}
			height={(size.height + 2 * pad) * unit}
			viewBox={`0 0 ${size.width + 2 * pad} ${size.height + 2 * pad}`}
			style={{
				display: 'block',
				marginTop: 16 * unit,
				alignSelf: align === 'center' ? 'center' : align === 'right' ? 'flex-end' : 'flex-start',
			}}
		>
			<path
				d={`M${pad} ${pad + size.top} ${size.path}`}
				fill="none"
				stroke={style.rule_colour}
				strokeWidth={size.stroke}
				strokeLinecap="round"
				strokeDasharray={length}
				strokeDashoffset={length * (1 - progress)}
			/>
		</svg>
	);
};

const Contours: React.FC<{colour: string; width: number; height: number; unit: number}> = ({
	colour,
	width,
	height,
	unit,
}) => {
	const cx = 0.258 * width;
	const cy = 0.583 * height;
	return (
		<svg width={width} height={height} style={{position: 'absolute', left: 0, top: 0}}>
			<g fill="none" stroke={colour} strokeWidth={2 * unit} transform={`rotate(-12 ${cx} ${cy})`}>
				{CONTOURS.map(([rx, ry]) => (
					<ellipse key={rx} cx={cx} cy={cy} rx={rx * unit} ry={ry * unit} />
				))}
			</g>
		</svg>
	);
};

export const TitleCard: React.FC<{style: TitleCardStyle; label: string; title: string}> = ({
	style,
	label,
	title,
}) => {
	const frame = useCurrentFrame();
	const {width, height, fps} = useVideoConfig();
	const layout = height > width ? style.portrait : style.landscape;
	const unit = Math.min(width, height) / 720;
	const appear = interpolate(frame, [0, 0.4 * fps], [0, 1], clamp);
	const rise = interpolate(frame, [0, 0.4 * fps], [0.02 * height, 0], clamp);
	const draw = interpolate(frame, [0.3 * fps, 0.9 * fps], [0, 1], clamp);
	const titleBox = {w: layout.title_box.w * width, h: layout.title_box.h * height};
	const text = style.title_font.case === 'upper' ? title.toUpperCase() : title;
	const titleSize = fitTitle(text, layout.title_size * height, style.title_font.line_height, titleBox);
	const justify = layout.align === 'center' ? 'center' : layout.align === 'right' ? 'flex-end' : 'flex-start';

	return (
		<AbsoluteFill style={{backgroundColor: style.background}}>
			{style.texture === 'contours' ? (
				<Contours colour={style.texture_colour} width={width} height={height} unit={unit} />
			) : null}
			<div
				style={{
					...place(layout.label_box, width, height),
					display: 'flex',
					alignItems: 'flex-end',
					justifyContent: justify,
					opacity: appear,
					transform: `translateY(${rise}px)`,
				}}
			>
				<span
					style={{
						fontFamily: fontFamily(style.label_font),
						fontWeight: style.label_font.weight,
						fontSize: layout.label_size * height,
						lineHeight: style.label_font.line_height,
						color: style.label_colour,
						textTransform: style.label_font.case === 'upper' ? 'uppercase' : 'none',
						letterSpacing: '0.08em',
					}}
				>
					{label}
				</span>
			</div>
			<div
				style={{
					...place(layout.title_box, width, height),
					display: 'flex',
					flexDirection: 'column',
					alignItems: justify,
					opacity: appear,
					transform: `translateY(${rise}px)`,
				}}
			>
				<div
					style={{
						fontFamily: fontFamily(style.title_font),
						fontWeight: style.title_font.weight,
						fontSize: titleSize,
						lineHeight: style.title_font.line_height,
						color: style.title_colour,
						textAlign: layout.align,
					}}
				>
					{text}
				</div>
				<Rule style={style} unit={unit} progress={draw} align={layout.align} />
			</div>
		</AbsoluteFill>
	);
};
