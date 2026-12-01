// Burned-in captions for a Short: one page at a time in a box centred on the brand's caption
// line, the word being spoken in the active colour. The Python side has already split the words
// into pages and lines that fit (media_pipeline/captions.py); a line that still runs long (one
// very long word) shrinks its page's text to fit the box.
import React from 'react';
import {AbsoluteFill, Sequence, useCurrentFrame, useVideoConfig} from 'remotion';
import {fontFamily} from './fonts';
import type {CaptionPage, CaptionStyle} from './shortTimeline';

const Page: React.FC<{style: CaptionStyle; page: CaptionPage; from: number}> = ({style, page, from}) => {
	const frame = useCurrentFrame();
	const {fps, width, height} = useVideoConfig();
	const t = (from + frame) / fps;
	const words = page.lines.flat();
	const active = words.reduce((found, word, index) => (word.start <= t ? index : found), -1);
	const longest = Math.max(...page.lines.map((line) => line.map((word) => word.text).join(' ').length));
	const size = style.size * height * Math.min(1, style.chars_per_line / Math.max(1, longest));
	const firsts = page.lines.map((_, n) => page.lines.slice(0, n).reduce((sum, line) => sum + line.length, 0));
	return (
		<AbsoluteFill>
			<div
				style={{
					position: 'absolute',
					left: 0,
					width,
					top: style.center_y * height,
					transform: 'translateY(-50%)',
					display: 'flex',
					justifyContent: 'center',
				}}
			>
				<div
					style={{
						position: 'relative',
						maxWidth: style.max_width * width,
						padding: `${style.padding_y * size}px ${style.padding_x * size}px`,
						boxSizing: 'border-box',
					}}
				>
					<div
						style={{
							position: 'absolute',
							inset: 0,
							backgroundColor: style.box_colour,
							opacity: style.box_opacity,
							borderRadius: 0.25 * size,
						}}
					/>
					{page.lines.map((line, n) => (
						<div
							key={n}
							style={{
								position: 'relative',
								whiteSpace: 'nowrap',
								textAlign: 'center',
								fontFamily: fontFamily(style.font),
								fontWeight: style.font.weight,
								fontSize: size,
								lineHeight: style.font.line_height,
								color: style.text_colour,
								textTransform: style.font.case === 'upper' ? 'uppercase' : 'none',
							}}
						>
							{line.map((word, m) => (
								<React.Fragment key={m}>
									{m ? ' ' : ''}
									<span style={{color: firsts[n] + m === active ? style.active_word_colour : undefined}}>
										{word.text}
									</span>
								</React.Fragment>
							))}
						</div>
					))}
				</div>
			</div>
		</AbsoluteFill>
	);
};

export const Captions: React.FC<{style: CaptionStyle; pages: CaptionPage[]}> = ({style, pages}) => {
	const {fps} = useVideoConfig();
	const frames = (seconds: number) => Math.round(seconds * fps);
	return (
		<>
			{pages.map((page, n) => (
				<Sequence
					key={n}
					name={`caption ${n + 1}`}
					from={frames(page.start)}
					durationInFrames={Math.max(1, frames(page.end) - frames(page.start))}
				>
					<Page style={style} page={page} from={frames(page.start)} />
				</Sequence>
			))}
		</>
	);
};
