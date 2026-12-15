// A Shot drawn as a scene (spec 50): the scene the registry holds for it, on its own clock
// (the Shot's start is its frame 0), given the Shot's length and the words spoken over it. A
// Shot whose scene is missing draws nothing, so the title card under it shows.
import React from 'react';
import type {SceneWord} from './kit';
import {SCENES} from './scenes/registry';

export type ShotScene = {id: string; words: SceneWord[]};

export const SceneShot: React.FC<{scene: ShotScene; seconds: number}> = ({scene, seconds}) => {
	const Drawn = SCENES[scene.id];
	return Drawn ? <Drawn seconds={seconds} words={scene.words} /> : null;
};
