// One graphic on its own, in 16:9 (`Graphic`) and natively in 9:16 (`GraphicVertical`): what the
// Graphics stage renders its stills from (remotion/stills.mjs). The asset in the props is the one
// laid out for that canvas; the length comes from `seconds`.
import React from 'react';
import {type CalculateMetadataFunction, Composition} from 'remotion';
import {GraphicStill} from './Graphic';
import {type GraphicProps, SAMPLE_GRAPHIC} from './graphicTypes';

const FPS = 30;

const fromSeconds: CalculateMetadataFunction<GraphicProps> = ({props}) => ({
	fps: FPS,
	durationInFrames: Math.max(1, Math.round(props.seconds * FPS)),
});

export const GraphicCompositions: React.FC = () => (
	<>
		<Composition
			id="Graphic"
			component={GraphicStill}
			width={1920}
			height={1080}
			fps={FPS}
			durationInFrames={1}
			defaultProps={SAMPLE_GRAPHIC}
			calculateMetadata={fromSeconds}
		/>
		<Composition
			id="GraphicVertical"
			component={GraphicStill}
			width={1080}
			height={1920}
			fps={FPS}
			durationInFrames={1}
			defaultProps={SAMPLE_GRAPHIC}
			calculateMetadata={fromSeconds}
		/>
	</>
);
