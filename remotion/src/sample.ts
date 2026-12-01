// A two-Segment timeline in the plain fallback style, with no audio, for the Studio
// (`npm run studio` in the working copy). Real renders always pass the timeline.json the
// Python render stage writes.
import type {Timeline} from './timeline';

const font = (family: string, weight: number, fallback: string, lineHeight: number) => ({
	family,
	weight,
	case: 'as-written' as const,
	line_height: lineHeight,
	fallback,
});

export const SAMPLE: Timeline = {
	schema: 1,
	code: 'P000',
	fps: 30,
	seconds: 8,
	title_card: {
		style: 'Plain',
		background: '#111111',
		title_colour: '#FFFFFF',
		label_colour: '#B3B3B3',
		title_font: font('Inter', 700, "'Segoe UI', Arial, sans-serif", 1.15),
		label_font: font('JetBrains Mono', 400, "Consolas, 'Courier New', monospace", 1.3),
		rule: 'none',
		rule_colour: '#B3B3B3',
		texture: 'none',
		texture_colour: '#222222',
		landscape: {
			label_box: {x: 0.1, y: 0.29, w: 0.8, h: 0.05},
			label_size: 0.028,
			title_box: {x: 0.1, y: 0.35, w: 0.8, h: 0.3},
			title_size: 0.07,
			align: 'center',
		},
		portrait: {
			label_box: {x: 0.08, y: 0.3, w: 0.78, h: 0.03},
			label_size: 0.018,
			title_box: {x: 0.08, y: 0.34, w: 0.78, h: 0.3},
			title_size: 0.043,
			align: 'center',
		},
	},
	segments: [
		{
			id: 'seg1',
			role: 'question',
			title: 'Why do rivers bend?',
			label: '1 of 2',
			start: 0,
			end: 4,
			narration: {file: '', start: 1, seconds: 3},
			lines: [],
		},
		{
			id: 'seg2',
			role: 'short-answer',
			title: 'The short answer',
			label: '2 of 2',
			start: 4,
			end: 8,
			narration: {file: '', start: 5, seconds: 3},
			lines: [],
		},
	],
	music: {file: '', volume: [], silent_db: -60},
};
