// A chart or map Shot, drawn from the asset the Python Graphics stage laid out for this canvas
// (see ./graphicTypes.ts) in the brand's colours and fonts. Its animation is fitted to how long the
// Shot is on screen (`seconds`, from the Narration's real timings): the frame fades in, then the
// data draws on (a line traced left to right, lifting over gaps in the data; bars rising; a basin's
// outline drawn), then the labels appear.
import React from 'react';
import {AbsoluteFill, Easing, interpolate, useCurrentFrame, useVideoConfig} from 'remotion';
import {fontFamily} from './fonts';
import type {ChartAsset, GraphicAsset, GraphicProps, GraphicStyle, MapAsset, ShotGraphic, Text} from './graphicTypes';

const clamp = {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'} as const;

// Seconds into the Shot: the frame fades in from 0 to `frame`, the data draws from `start` to
// `start + draw`, then the labels fade in over `labels`.
export const pacing = (seconds: number) => {
	const draw = Math.min(4.5, Math.max(0.6, seconds * 0.45));
	const start = Math.min(0.5, seconds * 0.1);
	return {frame: Math.min(0.5, seconds * 0.12) || 0.01, start, draw, labels: 0.5};
};

// The line's runs: it lifts at each index in `breaks`, so it never crosses a gap in the data.
const runsOf = (line: [number, number][], breaks: number[]) => {
	const cuts = [0, ...breaks, line.length];
	return cuts.slice(1).map((end, i) => line.slice(cuts[i], end)).filter((run) => run.length > 0);
};

const colour = (style: GraphicStyle, role: Text['role']) =>
	({text: style.text, muted: style.muted, accent: style.accent, highlight: style.highlight})[role];

const TextBlock: React.FC<{text: Text; style: GraphicStyle; opacity?: number; outline?: boolean}> = ({
	text,
	style,
	opacity = 1,
	outline = false,
}) => {
	const font = text.font === 'title' ? style.title_font : style.label_font;
	const left = text.align === 'left' ? text.x : text.align === 'center' ? text.x - text.w / 2 : text.x - text.w;
	return (
		<div
			style={{
				position: 'absolute',
				left,
				top: text.y,
				width: text.w,
				opacity,
				fontFamily: fontFamily(font),
				fontWeight: font.weight,
				fontSize: text.size,
				lineHeight: text.line_height,
				color: colour(style, text.role),
				textAlign: text.align,
				whiteSpace: 'nowrap',
				textShadow: outline
					? `0 0 ${text.size * 0.25}px ${style.background}, 0 0 ${text.size * 0.12}px ${style.background}`
					: undefined,
			}}
		>
			{text.lines.map((line, i) => (
				<div key={i}>{line}</div>
			))}
		</div>
	);
};

const Chart: React.FC<{asset: ChartAsset; style: GraphicStyle; t: number; seconds: number}> = ({
	asset,
	style,
	t,
	seconds,
}) => {
	const pace = pacing(seconds);
	const unit = Math.min(asset.width, asset.height) / 1080;
	const axes = interpolate(t, [0, pace.frame + 0.2], [0, 1], clamp);
	const drawn = interpolate(t, [pace.start, pace.start + pace.draw], [0, 1], {...clamp, easing: Easing.inOut(Easing.cubic)});
	const labels = interpolate(t, [pace.start + pace.draw, pace.start + pace.draw + pace.labels], [0, 1], clamp);
	const {plot} = asset;
	const tick = asset.tick_size;
	// Each run is traced while the pen passes over its stretch of the time axis, so the line draws
	// left to right at one pace and lifts across each gap.
	const runs = runsOf(asset.line, asset.breaks ?? []);
	const first = asset.line.length ? asset.line[0][0] : 0;
	const span = asset.line.length ? asset.line[asset.line.length - 1][0] - first : 0;
	const at = (x: number) => (span > 0 ? (x - first) / span : 0);
	const bars = asset.bars.length;
	return (
		<>
			<svg width={asset.width} height={asset.height} style={{position: 'absolute', left: 0, top: 0}}>
				<g opacity={axes}>
					{asset.y_ticks.map((tickMark) => (
						<line
							key={tickMark.y}
							x1={plot.x}
							x2={plot.x + plot.w}
							y1={tickMark.y}
							y2={tickMark.y}
							stroke={style.surface}
							strokeWidth={2 * unit}
						/>
					))}
					{asset.baseline !== null ? (
						<line
							x1={plot.x}
							x2={plot.x + plot.w}
							y1={asset.baseline}
							y2={asset.baseline}
							stroke={style.muted}
							strokeWidth={2 * unit}
						/>
					) : null}
					{asset.x_ticks.map((tickMark) => (
						<line
							key={tickMark.x}
							x1={tickMark.x}
							x2={tickMark.x}
							y1={plot.y + plot.h}
							y2={plot.y + plot.h + tick * 0.35}
							stroke={style.muted}
							strokeWidth={2 * unit}
						/>
					))}
				</g>
				{(asset.no_data ?? []).map((gap) => (
					<rect key={gap.x} x={gap.x} y={plot.y} width={gap.w} height={plot.h} fill={style.surface} opacity={0.5 * axes} />
				))}
				{asset.highlight ? (
					<rect
						x={asset.highlight.x}
						y={plot.y}
						width={asset.highlight.w}
						height={plot.h}
						fill={style.highlight}
						opacity={0.16 * labels}
					/>
				) : null}
				{asset.chart === 'line'
					? runs.map((run, i) => {
							const from = at(run[0][0]);
							const to = at(run[run.length - 1][0]);
							if (run.length === 1) {
								// A lone value between two gaps: a dot, once the pen reaches it.
								return <circle key={i} cx={run[0][0]} cy={run[0][1]} r={2.5 * unit} fill={style.accent} opacity={drawn >= from ? 1 : 0} />;
							}
							const traced = to > from ? interpolate(drawn, [from, to], [0, 1], clamp) : drawn >= from ? 1 : 0;
							return (
								<path
									key={i}
									d={run.map(([x, y], j) => `${j ? 'L' : 'M'}${x} ${y}`).join('')}
									fill="none"
									stroke={style.accent}
									strokeWidth={5 * unit}
									strokeLinejoin="round"
									strokeLinecap="round"
									pathLength={1}
									strokeDasharray="1 1"
									strokeDashoffset={1 - traced}
								/>
							);
						})
					: null}
				{asset.bars.map((bar, i) => {
					const rise = interpolate(drawn * (bars + 2) - i, [0, 2], [0, 1], clamp);
					const up = asset.baseline === null || bar.y < asset.baseline - 0.5;
					const h = bar.h * rise;
					return (
						<rect
							key={i}
							x={bar.x}
							y={up ? bar.y + bar.h - h : bar.y}
							width={bar.w}
							height={h}
							fill={bar.highlight ? style.highlight : style.accent}
							rx={Math.min(4 * unit, bar.w / 4)}
						/>
					);
				})}
			</svg>
			{asset.y_ticks.map((tickMark) => (
				<TextBlock
					key={tickMark.y}
					style={style}
					opacity={axes}
					text={{
						lines: [tickMark.label],
						x: plot.x - tick * 0.5,
						y: tickMark.y - tick * 0.6,
						w: tick * 8,
						size: tick,
						line_height: 1.2,
						font: 'label',
						role: 'muted',
						align: 'right',
					}}
				/>
			))}
			{asset.x_ticks.map((tickMark) => (
				<TextBlock
					key={tickMark.x}
					style={style}
					opacity={axes}
					text={{
						lines: [tickMark.label],
						x: tickMark.x,
						y: plot.y + plot.h + tick * 0.55,
						w: tick * 8,
						size: tick,
						line_height: 1.2,
						font: 'label',
						role: 'muted',
						align: 'center',
					}}
				/>
			))}
			<TextBlock text={asset.unit} style={style} opacity={axes} />
			{(asset.no_data ?? []).map((gap) => (
				<TextBlock key={gap.x} text={gap.label} style={style} opacity={0.75 * labels} />
			))}
			{asset.highlight ? <TextBlock text={asset.highlight.label} style={style} opacity={labels} outline /> : null}
		</>
	);
};

const MapShot: React.FC<{asset: MapAsset; style: GraphicStyle; t: number; seconds: number}> = ({
	asset,
	style,
	t,
	seconds,
}) => {
	const pace = pacing(seconds);
	const unit = Math.min(asset.width, asset.height) / 1080;
	const context = interpolate(t, [0, pace.frame + 0.3], [0, 1], clamp);
	const drawn = interpolate(t, [pace.start, pace.start + pace.draw], [0, 1], {...clamp, easing: Easing.inOut(Easing.cubic)});
	const filled = interpolate(t, [pace.start + pace.draw * 0.6, pace.start + pace.draw], [0, 1], clamp);
	const labelsAt = pace.start + pace.draw;
	const labels = interpolate(t, [labelsAt, labelsAt + pace.labels], [0, 1], clamp);
	const {frame} = asset;
	const clipId = `map-frame-${Math.round(frame.x)}-${Math.round(frame.y)}`;
	return (
		<>
			<svg width={asset.width} height={asset.height} style={{position: 'absolute', left: 0, top: 0}}>
				<defs>
					<clipPath id={clipId}>
						<rect x={frame.x} y={frame.y} width={frame.w} height={frame.h} />
					</clipPath>
				</defs>
				<g clipPath={`url(#${clipId})`}>
					{asset.context.map((part, i) => (
						<path
							key={`context-${i}`}
							d={part.d}
							fill={style.surface}
							fillOpacity={0.55}
							stroke={style.muted}
							strokeOpacity={0.7}
							strokeWidth={1.5 * unit}
							strokeLinejoin="round"
							opacity={context}
						/>
					))}
					{asset.basins.map((basin, i) => (
						<g key={`basin-${i}`}>
							<path d={basin.d} fill={style.accent} fillOpacity={0.22 * filled} stroke="none" />
							<path
								d={basin.d}
								fill="none"
								stroke={style.accent}
								strokeWidth={4 * unit}
								strokeLinejoin="round"
								pathLength={1}
								strokeDasharray="1 1"
								strokeDashoffset={1 - drawn}
							/>
						</g>
					))}
					{asset.points.map((point, i) => {
						const pop = interpolate(t, [labelsAt + i * 0.15, labelsAt + i * 0.15 + 0.3], [0, 1], {
							...clamp,
							easing: Easing.out(Easing.back(2)),
						});
						return (
							<circle
								key={`point-${i}`}
								cx={point.x}
								cy={point.y}
								r={point.r * pop}
								fill={style.highlight}
								stroke={style.background}
								strokeWidth={2.5 * unit}
							/>
						);
					})}
				</g>
				<g opacity={context}>
					<line
						x1={asset.scale.x}
						x2={asset.scale.x + asset.scale.w}
						y1={asset.scale.y}
						y2={asset.scale.y}
						stroke={style.muted}
						strokeWidth={3 * unit}
					/>
					{[asset.scale.x, asset.scale.x + asset.scale.w].map((x) => (
						<line key={x} x1={x} x2={x} y1={asset.scale.y - 8 * unit} y2={asset.scale.y + 2 * unit} stroke={style.muted} strokeWidth={3 * unit} />
					))}
				</g>
			</svg>
			<TextBlock text={asset.scale.label} style={style} opacity={context} />
			{asset.basins.map((basin, i) => (
				<TextBlock key={`basin-label-${i}`} text={basin.label} style={style} opacity={labels} outline />
			))}
			{asset.points.map((point, i) => (
				<TextBlock key={`point-label-${i}`} text={point.label} style={style} opacity={labels} outline />
			))}
		</>
	);
};

// One graphic asset on its own canvas, animated over `seconds`.
export const Graphic: React.FC<{asset: GraphicAsset; style: GraphicStyle; seconds: number}> = ({
	asset,
	style,
	seconds,
}) => {
	const frame = useCurrentFrame();
	const {fps} = useVideoConfig();
	const t = frame / fps;
	const pace = pacing(seconds);
	const appear = interpolate(t, [0, pace.frame], [0, 1], clamp);
	return (
		<AbsoluteFill style={{backgroundColor: style.background}}>
			<div style={{position: 'absolute', left: 0, top: 0, width: asset.width, height: asset.height}}>
				{asset.type === 'chart' ? (
					<Chart asset={asset} style={style} t={t} seconds={seconds} />
				) : (
					<MapShot asset={asset} style={style} t={t} seconds={seconds} />
				)}
				<TextBlock text={asset.title} style={style} opacity={appear} />
				<TextBlock text={asset.credit} style={style} opacity={appear} />
			</div>
		</AbsoluteFill>
	);
};

// A Shot's graphic in the layout of this canvas (16:9 landscape or 9:16 portrait), or nothing
// when it has none for this layout (the title card under it then shows).
export const GraphicShot: React.FC<{graphic: ShotGraphic; style: GraphicStyle; seconds: number}> = ({
	graphic,
	style,
	seconds,
}) => {
	const {width, height} = useVideoConfig();
	const asset = height > width ? graphic.portrait : graphic.landscape;
	return asset ? <Graphic asset={asset} style={style} seconds={seconds} /> : null;
};

// The `Graphic` and `GraphicVertical` compositions: one asset, as the Graphics stage's stills show it.
export const GraphicStill: React.FC<GraphicProps> = ({style, graphic, seconds}) => (
	<Graphic asset={graphic} style={style} seconds={seconds} />
);
