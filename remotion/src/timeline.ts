// The timeline the Python render stage writes (media_pipeline/master.py) and every
// composition reads as its props. Times are seconds into the Master; layout numbers are
// fractions of the canvas, so one timeline serves 16:9 and 9:16 (ADR 0002).
import type {GraphicStyle, ShotWindow} from './graphicTypes';

export type Box = {x: number; y: number; w: number; h: number};

export type TitleLayout = {
	label_box: Box;
	label_size: number; // fraction of canvas height
	title_box: Box;
	title_size: number; // fraction of canvas height
	align: 'left' | 'center' | 'right';
};

export type Font = {
	family: string;
	weight: number;
	case: 'upper' | 'as-written';
	line_height: number;
	fallback: string;
};

export type TitleCardStyle = {
	style: string; // the brand style's label, such as "Plain"
	background: string;
	title_colour: string;
	label_colour: string;
	title_font: Font;
	label_font: Font;
	rule: 'waterline' | 'meander' | 'none';
	rule_colour: string;
	texture: 'contours' | 'none';
	texture_colour: string;
	landscape: TitleLayout;
	portrait: TitleLayout;
};

export type Line = {id: string; start: number; end: number};

export type Segment = {
	id: string;
	role: string;
	title: string;
	label: string;
	start: number; // the cut to this Segment
	end: number; // the cut to the next one
	narration: {file: string; start: number; seconds: number};
	lines: Line[];
	shots?: ShotWindow[]; // when each Shot is on screen; a graphic Shot covers the title card
};

export type VolumePoint = {t: number; db: number};

// The Sources card (spec 40) a Master and each Short end on, laid out by the Python render stage
// (media_pipeline/sources_card.py) in pixels of each canvas it is drawn on (1920x1080, 1080x1920).
export type CardText = {
	lines: string[]; // already wrapped to fit `w`
	x: number; // the left edge, or the centre when `align` is 'center'
	y: number; // the top of the first line
	w: number;
	size: number;
	line_height: number;
	font: 'title' | 'body'; // the style's heading or body font
	role: 'text' | 'muted' | 'accent';
	align: 'left' | 'center';
};

export type CardEntry = {source: string; label: CardText; text: CardText}; // a Source: its number and short form

export type CardPage = {start: number; end: number; entries: CardEntry[]}; // seconds into the card

export type CardCanvas = {
	width: number;
	height: number;
	area: Box; // where the Sources go, in pixels
	title: CardText;
	note: CardText | null;
	pages: CardPage[]; // the last holds to the card's last frame
};

export type SourcesCardStyle = {
	style: string;
	background: string;
	text: string;
	muted: string;
	accent: string;
	title_font: Font;
	body_font: Font;
};

export type SourcesCardTimeline = {
	start: number; // seconds into the video
	end: number; // the video's last frame
	seconds: number;
	sources: string[]; // the Source IDs listed
	style: SourcesCardStyle;
	fallback?: boolean; // a Short's card showing one line, "Sources: see the full video"
	landscape?: CardCanvas;
	portrait?: CardCanvas;
};

export type Timeline = {
	schema: 1;
	code: string;
	fps: number;
	seconds: number;
	title_card: TitleCardStyle;
	segments: Segment[];
	music: {file: string; volume: VolumePoint[]; silent_db: number};
	graphic_style?: GraphicStyle; // how chart and map Shots are drawn (./graphicTypes.ts)
	sources_card?: SourcesCardTimeline; // the card the Master ends on (./SourcesCard.tsx)
};

// The music's gain at `t` seconds: straight lines in dB between the volume points,
// silence at or below `silent_db`.
export const musicGain = (music: Timeline['music'], t: number): number => {
	const points = music.volume;
	if (points.length === 0) {
		return 0;
	}
	let db = points[points.length - 1].db;
	if (t <= points[0].t) {
		db = points[0].db;
	} else {
		for (let i = 1; i < points.length; i++) {
			const a = points[i - 1];
			const b = points[i];
			if (t <= b.t) {
				db = b.t === a.t ? b.db : a.db + ((b.db - a.db) * (t - a.t)) / (b.t - a.t);
				break;
			}
		}
	}
	return db <= music.silent_db ? 0 : Math.pow(10, db / 20);
};
