// The scenes the Master and Shorts can show, by Shot ID. In the repo it holds only the sample;
// the Scenes stage (media_pipeline/scenes.py) writes the working copy's version, importing the
// Production's own scenes (content/productions/P###/scenes/<shot>.tsx) beside the sample.
import type {SceneComponent} from '../kit';
import {SampleScene} from './sample';

export const SCENES: Record<string, SceneComponent> = {sample: SampleScene};
