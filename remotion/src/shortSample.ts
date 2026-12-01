// A 6-second Short in the plain fallback style, with no audio, for the Studio (`npm run studio`
// in the working copy). Real renders always pass the timeline.json the Python render stage writes.
import {SAMPLE} from './sample';
import type {ShortTimeline} from './shortTimeline';

const word = (text: string, start: number) => ({text, start, end: start + 0.3});

export const SHORT_SAMPLE: ShortTimeline = {
	schema: 1,
	code: 'P000',
	short: 'short1',
	fps: 30,
	seconds: 6,
	question: 'Why do rivers bend?',
	title_card: SAMPLE.title_card,
	visuals: [
		{id: 'short1.hook', shots: [], start: 0, end: 2.5, label: '', title: 'Why do rivers bend?', asset: null},
		{id: 'seg1.shot1', shots: ['seg1.shot1'], start: 2.5, end: 6, label: '', title: 'The short answer', asset: null},
	],
	narration: [],
	caption_style: {
		font: {family: 'Inter', weight: 700, case: 'as-written', line_height: 1.2, fallback: "'Segoe UI', Arial, sans-serif"},
		size: 0.042,
		text_colour: '#FFFFFF',
		active_word_colour: '#FFD60A',
		box_colour: '#111111',
		box_opacity: 0.7,
		center_y: 0.66,
		max_width: 0.7,
		max_lines: 2,
		padding_x: 0.4,
		padding_y: 0.15,
		chars_per_line: 14,
	},
	captions: [
		{start: 0.3, end: 1.8, lines: [[word('Rivers', 0.3), word('almost', 0.7)], [word('never', 1.1)]]},
		{start: 3, end: 5, lines: [[word('Fast', 3), word('water', 3.4)], [word('outside.', 3.8)]]},
	],
	music: {file: '', volume: [], silent_db: -60},
};
