// One scene on its own, in 16:9 (`Scene`) and natively in 9:16 (`SceneVertical`): what the Scenes
// stage renders its stills from (remotion/stills.mjs). The length comes from `seconds`.
import React from 'react';
import {type CalculateMetadataFunction, Composition} from 'remotion';
import type {SceneWord} from './kit';
import {SceneShot} from './SceneShot';

const FPS = 30;

export type SceneStillProps = {scene: string; seconds: number; words: SceneWord[]};

const SAMPLE_PROPS: SceneStillProps = {
	scene: 'sample',
	seconds: 13,
	words: 'So it is the land sinking'.split(' ').map((text, n) => ({text, start: 1 + n * 0.4, end: 1.3 + n * 0.4})),
};

const SceneStill: React.FC<SceneStillProps> = ({scene, seconds, words}) => (
	<SceneShot scene={{id: scene, words}} seconds={seconds} />
);

const fromSeconds: CalculateMetadataFunction<SceneStillProps> = ({props}) => ({
	fps: FPS,
	durationInFrames: Math.max(1, Math.round(props.seconds * FPS)),
});

export const SceneCompositions: React.FC = () => (
	<>
		<Composition id="Scene" component={SceneStill} width={1920} height={1080} fps={FPS} durationInFrames={1}
			defaultProps={SAMPLE_PROPS} calculateMetadata={fromSeconds} />
		<Composition id="SceneVertical" component={SceneStill} width={1080} height={1920} fps={FPS} durationInFrames={1}
			defaultProps={SAMPLE_PROPS} calculateMetadata={fromSeconds} />
	</>
);
