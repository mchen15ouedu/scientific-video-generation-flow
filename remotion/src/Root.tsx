// Two compositions share one timeline component (ADR 0002): the 16:9 Master, and the same
// timeline laid out natively in 9:16. Their length and frame rate come from the timeline.
// A third, `Short`, renders one Short natively in 9:16 from its own timeline (shortTimeline.ts).
// `Graphic*` and `Scene*` show one chart or map graphic, or one scene, on its own for stills, and
// `SourcesCard*` the Sources card (spec 40), for the stills linked in the Production Doc.
import React from 'react';
import {type CalculateMetadataFunction, Composition} from 'remotion';
import {GraphicCompositions} from './GraphicCompositions';
import {Master} from './Master';
import {SceneCompositions} from './SceneCompositions';
import {SAMPLE, SAMPLE_CARD} from './sample';
import {Short} from './Short';
import {SHORT_SAMPLE} from './shortSample';
import type {ShortTimeline} from './shortTimeline';
import {SourcesCardStill, type SourcesCardProps} from './SourcesCard';
import type {Timeline} from './timeline';

const fromTimeline: CalculateMetadataFunction<Timeline> = ({props}) => ({
	fps: props.fps,
	durationInFrames: Math.max(1, Math.round(props.seconds * props.fps)),
});

const fromShortTimeline: CalculateMetadataFunction<ShortTimeline> = ({props}) => ({
	fps: props.fps,
	durationInFrames: Math.max(1, Math.round(props.seconds * props.fps)),
});

const CARD_FPS = 30; // as media_pipeline/timeline.py's FPS: a still's frame counts from the card's start

const fromCardSeconds: CalculateMetadataFunction<SourcesCardProps> = ({props}) => ({
	fps: CARD_FPS,
	durationInFrames: Math.max(1, Math.round(props.seconds * CARD_FPS)),
});

export const Root: React.FC = () => (
	<>
		<Composition
			id="Master"
			component={Master}
			width={1920}
			height={1080}
			fps={30}
			durationInFrames={1}
			defaultProps={SAMPLE}
			calculateMetadata={fromTimeline}
		/>
		<Composition
			id="MasterVertical"
			component={Master}
			width={1080}
			height={1920}
			fps={30}
			durationInFrames={1}
			defaultProps={SAMPLE}
			calculateMetadata={fromTimeline}
		/>
		<Composition
			id="Short"
			component={Short}
			width={1080}
			height={1920}
			fps={30}
			durationInFrames={1}
			defaultProps={SHORT_SAMPLE}
			calculateMetadata={fromShortTimeline}
		/>
		<Composition
			id="SourcesCard"
			component={SourcesCardStill}
			width={1920}
			height={1080}
			fps={CARD_FPS}
			durationInFrames={1}
			defaultProps={SAMPLE_CARD}
			calculateMetadata={fromCardSeconds}
		/>
		<Composition
			id="SourcesCardVertical"
			component={SourcesCardStill}
			width={1080}
			height={1920}
			fps={CARD_FPS}
			durationInFrames={1}
			defaultProps={SAMPLE_CARD}
			calculateMetadata={fromCardSeconds}
		/>
		<GraphicCompositions />
		<SceneCompositions />
	</>
);
