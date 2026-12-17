// A Short, natively in 9:16 (ADR 0002): the Hook over a card asking the Short's question, then
// each Segment's Shots under its clean Narration, burned-in captions over everything, and the
// music under it all, its volume following the curve the Python side computed. A chart or map Shot
// draws its 9:16 graphic, animated over the Shot's length (./Graphic.tsx); a Shot with a scene
// (spec 50) draws it natively in 9:16, moving on the words; another Shot with a 9:16 asset shows
// it whole (scaled to fit, never cropped); one without shows a 9:16 title card. The Short ends on
// its Sources card (spec 40), over the captions, held to the last frame.
import React from 'react';
import {AbsoluteFill, Html5Audio, Img, OffthreadVideo, Sequence, staticFile, useVideoConfig} from 'remotion';
import {Captions} from './Captions';
import {GraphicShot} from './Graphic';
import {SceneShot} from './SceneShot';
import type {ShortTimeline} from './shortTimeline';
import {SourcesCard} from './SourcesCard';
import {TitleCard} from './TitleCard';
import {musicGain} from './timeline';

const VIDEO = /\.(mp4|webm|mov|m4v)$/i;
const WHOLE: React.CSSProperties = {width: '100%', height: '100%', objectFit: 'contain'};

const Asset: React.FC<{file: string; background: string}> = ({file, background}) => (
	<AbsoluteFill style={{backgroundColor: background}}>
		{VIDEO.test(file) ? (
			<OffthreadVideo src={staticFile(file)} muted style={WHOLE} />
		) : (
			<Img src={staticFile(file)} style={WHOLE} />
		)}
	</AbsoluteFill>
);

export const Short: React.FC<ShortTimeline> = (timeline) => {
	const {fps} = useVideoConfig();
	const frames = (seconds: number) => Math.round(seconds * fps);
	return (
		<AbsoluteFill style={{backgroundColor: timeline.title_card.background}}>
			{timeline.visuals.map((visual) => (
				<Sequence
					key={visual.id}
					name={visual.id}
					from={frames(visual.start)}
					durationInFrames={Math.max(1, frames(visual.end) - frames(visual.start))}
				>
					{visual.graphic && timeline.graphic_style ? (
						<GraphicShot
							graphic={visual.graphic}
							style={timeline.graphic_style}
							seconds={visual.end - visual.start}
						/>
					) : visual.scene ? (
						<SceneShot scene={visual.scene} seconds={visual.end - visual.start} />
					) : visual.asset ? (
						<Asset file={visual.asset} background={timeline.title_card.background} />
					) : (
						<TitleCard style={timeline.title_card} label={visual.label} title={visual.title} />
					)}
				</Sequence>
			))}
			{timeline.narration.map((playing) =>
				playing.file ? (
					<Sequence key={playing.id} name={`${playing.id} narration`} from={frames(playing.start)}>
						<Html5Audio src={staticFile(playing.file)} />
					</Sequence>
				) : null,
			)}
			<Captions style={timeline.caption_style} pages={timeline.captions} />
			{timeline.sources_card ? (
				<Sequence
					name="Sources card"
					from={frames(timeline.sources_card.start)}
					durationInFrames={Math.max(1, frames(timeline.sources_card.end) - frames(timeline.sources_card.start))}
				>
					<SourcesCard card={timeline.sources_card} />
				</Sequence>
			) : null}
			{timeline.music.file ? (
				<Html5Audio
					src={staticFile(timeline.music.file)}
					volume={(frame) => musicGain(timeline.music, frame / fps)}
				/>
			) : null}
		</AbsoluteFill>
	);
};
