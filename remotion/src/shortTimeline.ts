// The timeline of one Short, which the Python render stage writes (media_pipeline/short_timeline.py)
// and the `Short` composition reads as its props. Times are seconds into the Short. A Short is laid
// out natively in 9:16 from its Segments, never cropped from the Master (ADR 0002).
import type {GraphicStyle, ShotGraphic} from './graphicTypes';
import type {ShotScene} from './SceneShot';
import type {Font, SourcesCardTimeline, TitleCardStyle, VolumePoint} from './timeline';

// What shows on screen: the Hook's question card, then each Segment's Shots. A Shot with a 9:16
// asset (an image or a video in the public folder) shows it; one without is a 9:16 title card.
export type Visual = {
	id: string;
	shots: string[]; // the Shot IDs it stands for: none for the Hook's card
	start: number;
	end: number;
	label: string;
	title: string;
	asset: string | null; // path in the public folder, such as "shots/seg3.shot1.png"
	graphic?: ShotGraphic | null; // a chart or map Shot's graphic, drawn and animated in place of its still
	scene?: ShotScene | null; // a Shot's scene (spec 50), drawn natively in 9:16 in place of its asset or title card
};

export type Playing = {id: string; file: string; start: number; seconds: number};

export type CaptionWord = {text: string; start: number; end: number};

// One caption page: up to `max_lines` lines of words, shown from `start` to `end`.
export type CaptionPage = {start: number; end: number; lines: CaptionWord[][]};

export type CaptionStyle = {
	font: Font;
	size: number; // fraction of the frame's height
	text_colour: string;
	active_word_colour: string; // the word being spoken
	box_colour: string;
	box_opacity: number;
	center_y: number; // the caption block's vertical centre, as a fraction of the height
	max_width: number; // the box's width, padding included, as a fraction of the width
	max_lines: number;
	padding_x: number; // in font sizes
	padding_y: number;
	chars_per_line: number; // how many characters the Python side fitted on a line
};

export type ShortTimeline = {
	schema: 1;
	code: string;
	short: string;
	fps: number;
	seconds: number;
	question: string;
	title_card: TitleCardStyle;
	visuals: Visual[];
	narration: Playing[];
	caption_style: CaptionStyle;
	captions: CaptionPage[];
	music: {file: string; volume: VolumePoint[]; silent_db: number};
	graphic_style?: GraphicStyle; // how chart and map Shots are drawn (./graphicTypes.ts)
	sources_card?: SourcesCardTimeline; // the card the Short ends on, in 9:16 only (./SourcesCard.tsx)
};
