// The graphic assets the Python Graphics stage writes (media_pipeline/charts.py, maps.py), one per
// Shot and layout, and the brand style they are drawn in (media_pipeline/brand.py). Every
// coordinate is a pixel of the asset's own canvas (1920x1080 or 1080x1920): each layout is laid
// out natively, never cropped (ADR 0002). Colours are brand roles, applied at render time.
import type {ShotScene} from './SceneShot';
import type {Font} from './timeline';

export type Role = 'text' | 'muted' | 'accent' | 'highlight';

export type Text = {
	lines: string[];
	x: number; // the left, centre or right edge, by `align`
	y: number; // the top of the first line
	w: number;
	size: number;
	line_height: number;
	font: 'title' | 'label';
	role: Role;
	align: 'left' | 'center' | 'right';
};

export type Rect = {x: number; y: number; w: number; h: number};

type Common = {width: number; height: number; title: Text; credit: Text};

export type ChartAsset = Common & {
	type: 'chart';
	chart: 'line' | 'bar';
	unit: Text;
	plot: Rect;
	tick_size: number;
	y_ticks: {y: number; label: string}[];
	x_ticks: {x: number; label: string}[];
	baseline: number | null;
	line: [number, number][];
	// Where the line lifts and starts again: the index in `line` of each point after a gap (missing
	// periods). Assets built before gaps were drawn have none.
	breaks?: number[];
	bars: (Rect & {highlight: boolean})[];
	// A faint band over each gap longer than 5 years, labelled "no data": its first and last missing
	// period (YYYY, YYYY-MM or YYYY-MM-DD), where it lies, and the label.
	no_data?: {from: string; to: string; x: number; w: number; label: Text}[];
	highlight: {x: number; w: number; label: Text} | null;
};

export type MapAsset = Common & {
	type: 'map';
	frame: Rect;
	context: {d: string}[];
	basins: {d: string; label: Text}[];
	points: {x: number; y: number; r: number; label: Text}[];
	scale: {x: number; y: number; w: number; label: Text};
};

export type GraphicAsset = ChartAsset | MapAsset;

// One graphic Shot in a timeline: its asset in each layout.
export type ShotGraphic = {landscape?: GraphicAsset; portrait?: GraphicAsset};

// When a Segment's Shot is on screen (seconds into the video); `graphic` is null for a Shot
// that shows the Segment's title card.
// A Shot's time on screen in the Master: its chart or map graphic, else its scene (spec 50; the
// words spoken over it, timed from the Shot's start), else its Segment's title card.
export type ShotWindow = {
	id: string;
	kind: string;
	start: number;
	end: number;
	graphic: ShotGraphic | null;
	scene?: ShotScene | null;
};

export type GraphicStyle = {
	style: string;
	background: string;
	surface: string;
	text: string;
	muted: string;
	accent: string;
	highlight: string;
	title_font: Font;
	label_font: Font;
};

// The props of the `Graphic` and `GraphicVertical` compositions: one asset, as the Graphics
// stage renders its stills.
export type GraphicProps = {style: GraphicStyle; graphic: GraphicAsset; seconds: number};

const font = (family: string, weight: number, fallback: string, lineHeight: number): Font => ({
	family,
	weight,
	case: 'as-written',
	line_height: lineHeight,
	fallback,
});

const text = (lines: string[], x: number, y: number, size: number, extra: Partial<Text> = {}): Text => ({
	lines,
	x,
	y,
	w: 1600,
	size,
	line_height: 1.2,
	font: 'label',
	role: 'muted',
	align: 'left',
	...extra,
});

// A small line chart in the plain fallback style, for the Studio.
export const SAMPLE_GRAPHIC: GraphicProps = {
	seconds: 6,
	style: {
		style: 'Plain',
		background: '#111111',
		surface: '#222222',
		text: '#FFFFFF',
		muted: '#B3B3B3',
		accent: '#FFFFFF',
		highlight: '#FFD60A',
		title_font: font('Inter', 700, "'Segoe UI', Arial, sans-serif", 1.15),
		label_font: font('JetBrains Mono', 400, "Consolas, 'Courier New', monospace", 1.3),
	},
	graphic: {
		type: 'chart',
		chart: 'line',
		width: 1920,
		height: 1080,
		title: text(['A sample chart'], 134, 81, 56, {font: 'title', role: 'text'}),
		unit: text(['Flow (ft³/s)'], 150, 221, 27),
		credit: text(['Source: a sample. Data retrieved 2026-12-01.'], 134, 956, 20),
		plot: {x: 250, y: 281, w: 1536, h: 583},
		tick_size: 26,
		y_ticks: [
			{y: 864, label: '0'},
			{y: 572, label: '500k'},
			{y: 281, label: '1M'},
		],
		x_ticks: [
			{x: 250, label: '2020'},
			{x: 1786, label: '2025'},
		],
		baseline: 864,
		line: [
			[250, 700],
			[634, 500],
			[1018, 620],
			[1402, 350],
			[1786, 560],
		],
		breaks: [3],
		bars: [],
		no_data: [{from: '2023', to: '2023', x: 1100, w: 220, label: text(['no data'], 1210, 815, 26, {align: 'center', w: 150})}],
		highlight: null,
	},
};
