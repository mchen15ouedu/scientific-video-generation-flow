// The Sources card (spec 40): the held card a Master ends on, listing every Source of its Research
// Brief in short form, and the lighter one each Short ends on. The Python render stage lays it out
// for each canvas (media_pipeline/sources_card.py); this draws the one for the canvas it is on, in
// the brand's colours and fonts: the title and the note under it fade in, then each page in turn,
// the last holding to the last frame. `SourcesCardStill` shows it on its own for the stills linked
// in the Production Doc.
import React from 'react';
import {AbsoluteFill, interpolate, useCurrentFrame, useVideoConfig} from 'remotion';
import {fontFamily} from './fonts';
import type {CardText, SourcesCardStyle, SourcesCardTimeline} from './timeline';

const clamp = {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'} as const;
const FADE = 0.4; // seconds the card, and each page after the first, takes to fade in

const colour = (style: SourcesCardStyle, role: CardText['role']) =>
	({text: style.text, muted: style.muted, accent: style.accent})[role];

const Block: React.FC<{text: CardText; style: SourcesCardStyle; opacity: number}> = ({text, style, opacity}) => {
	const font = text.font === 'title' ? style.title_font : style.body_font;
	return (
		<div
			style={{
				position: 'absolute',
				left: text.align === 'center' ? text.x - text.w / 2 : text.x,
				top: text.y,
				width: text.w,
				opacity,
				fontFamily: fontFamily(font),
				fontWeight: font.weight,
				fontSize: text.size,
				lineHeight: text.line_height,
				color: colour(style, text.role),
				textAlign: text.align,
				textTransform: font.case === 'upper' ? 'uppercase' : 'none',
				whiteSpace: 'nowrap',
			}}
		>
			{text.lines.map((line, i) => (
				<div key={i}>{line}</div>
			))}
		</div>
	);
};

export const SourcesCard: React.FC<{card: SourcesCardTimeline}> = ({card}) => {
	const frame = useCurrentFrame();
	const {width, height, fps} = useVideoConfig();
	const canvas = (height > width ? card.portrait : card.landscape) ?? card.landscape ?? card.portrait;
	if (!canvas || canvas.pages.length === 0) {
		return <AbsoluteFill style={{backgroundColor: card.style.background}} />;
	}
	const t = frame / fps;
	const found = canvas.pages.findIndex((page) => t < page.end);
	const page = canvas.pages[found === -1 ? canvas.pages.length - 1 : found];
	const appear = interpolate(t, [0, FADE], [0, 1], clamp);
	const turn = page.start > 0 ? interpolate(t, [page.start, page.start + FADE], [0, 1], clamp) : appear;
	return (
		<AbsoluteFill style={{backgroundColor: card.style.background}}>
			<div
				style={{
					position: 'absolute',
					width: canvas.width,
					height: canvas.height,
					transform: `scale(${width / canvas.width}, ${height / canvas.height})`,
					transformOrigin: 'top left',
				}}
			>
				<Block text={canvas.title} style={card.style} opacity={appear} />
				{canvas.note ? <Block text={canvas.note} style={card.style} opacity={appear} /> : null}
				{page.entries.map((entry) => (
					<React.Fragment key={entry.source}>
						<Block text={entry.label} style={card.style} opacity={turn} />
						<Block text={entry.text} style={card.style} opacity={turn} />
					</React.Fragment>
				))}
			</div>
		</AbsoluteFill>
	);
};

// A still's props: the card (its times counted from its own start) and its length.
export type SourcesCardProps = {card: SourcesCardTimeline; seconds: number};

export const SourcesCardStill: React.FC<SourcesCardProps> = ({card}) => <SourcesCard card={card} />;
