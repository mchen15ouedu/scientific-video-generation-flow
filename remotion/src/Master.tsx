// The Master's timeline: each Segment's title card from its cut to the next, covered by its
// chart and map Shots' graphics and its other Shots' scenes (spec 50) while their lines are
// spoken, each scene on its own clock and moving on the words, its clean Narration a moment
// after the cut, then the Sources card (spec 40) held to the last frame, and the music under
// everything, its volume following the curve the Python side computed from when the creator
// speaks. An empty file name (the Studio's sample) plays nothing.
import React from 'react';
import {AbsoluteFill, Html5Audio, Sequence, staticFile, useVideoConfig} from 'remotion';
import {GraphicShot} from './Graphic';
import {SceneShot} from './SceneShot';
import {SourcesCard} from './SourcesCard';
import {TitleCard} from './TitleCard';
import {musicGain, type Timeline} from './timeline';

export const Master: React.FC<Timeline> = (timeline) => {
	const {fps} = useVideoConfig();
	const frames = (seconds: number) => Math.round(seconds * fps);
	return (
		<AbsoluteFill style={{backgroundColor: timeline.title_card.background}}>
			{timeline.segments.map((segment) => (
				<Sequence
					key={segment.id}
					name={segment.id}
					from={frames(segment.start)}
					durationInFrames={Math.max(1, frames(segment.end) - frames(segment.start))}
				>
					<TitleCard style={timeline.title_card} label={segment.label} title={segment.title} />
					{timeline.graphic_style
						? (segment.shots ?? []).map((shot) =>
								shot.graphic ? (
									<Sequence
										key={shot.id}
										name={shot.id}
										from={frames(shot.start) - frames(segment.start)}
										durationInFrames={Math.max(1, frames(shot.end) - frames(shot.start))}
									>
										<GraphicShot
											graphic={shot.graphic}
											style={timeline.graphic_style!}
											seconds={shot.end - shot.start}
										/>
									</Sequence>
								) : null,
							)
						: null}
					{(segment.shots ?? []).map((shot) =>
						shot.scene && !shot.graphic ? (
							<Sequence
								key={`${shot.id} scene`}
								name={`${shot.id} scene`}
								from={frames(shot.start) - frames(segment.start)}
								durationInFrames={Math.max(1, frames(shot.end) - frames(shot.start))}
							>
								<SceneShot scene={shot.scene} seconds={shot.end - shot.start} />
							</Sequence>
						) : null,
					)}
					{segment.narration.file ? (
						<Sequence
							name={`${segment.id} narration`}
							from={frames(segment.narration.start) - frames(segment.start)}
						>
							<Html5Audio src={staticFile(segment.narration.file)} />
						</Sequence>
					) : null}
				</Sequence>
			))}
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
