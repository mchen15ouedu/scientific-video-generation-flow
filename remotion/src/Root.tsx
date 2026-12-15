// Two compositions share one timeline component (ADR 0002): the 16:9 Master, and the same
// timeline laid out natively in 9:16. Their length and frame rate come from the timeline.
// A third, `Short`, renders one Short natively in 9:16 from its own timeline (shortTimeline.ts).
// `Graphic*` and `Scene*` show one chart or map graphic, or one scene, on its own for stills.
import React from 'react';
import {type CalculateMetadataFunction, Composition} from 'remotion';
import {GraphicCompositions} from './GraphicCompositions';
import {Master} from './Master';
import {SceneCompositions} from './SceneCompositions';
import {SAMPLE} from './sample';
import {Short} from './Short';
import {SHORT_SAMPLE} from './shortSample';
import type {ShortTimeline} from './shortTimeline';
import type {Timeline} from './timeline';

const fromTimeline: CalculateMetadataFunction<Timeline> = ({props}) => ({
	fps: props.fps,
	durationInFrames: Math.max(1, Math.round(props.seconds * props.fps)),
});

const fromShortTimeline: CalculateMetadataFunction<ShortTimeline> = ({props}) => ({
	fps: props.fps,
	durationInFrames: Math.max(1, Math.round(props.seconds * props.fps)),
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
		<GraphicCompositions />
		<SceneCompositions />
	</>
);
