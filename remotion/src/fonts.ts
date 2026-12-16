// Title-card and caption fonts of the brand styles in brand/brand.json, loaded from Google Fonts
// (all OFL-1.1). A family not listed here falls back to the style's fallback stack.
import {loadFont as fraunces} from '@remotion/google-fonts/Fraunces';
import {loadFont as ibmPlexMono} from '@remotion/google-fonts/IBMPlexMono';
import {loadFont as inter} from '@remotion/google-fonts/Inter';
import {loadFont as jetBrainsMono} from '@remotion/google-fonts/JetBrainsMono';
import {loadFont as sourceSans3} from '@remotion/google-fonts/SourceSans3';
import {loadFont as atkinsonHyperlegible} from '@remotion/google-fonts/AtkinsonHyperlegible';
import type {Font} from './timeline';

type Loader = (
	style: 'normal',
	options: {weights: string[]; subsets: string[]},
) => {fontFamily: string};

const LOADERS: Record<string, Loader> = {
	Inter: inter as unknown as Loader,
	'JetBrains Mono': jetBrainsMono as unknown as Loader,
	Fraunces: fraunces as unknown as Loader,
	'IBM Plex Mono': ibmPlexMono as unknown as Loader,
	'Atkinson Hyperlegible': atkinsonHyperlegible as unknown as Loader, // captions on Shorts
	'Source Sans 3': sourceSans3 as unknown as Loader, // a body font: the Sources card's Sources
};

const loaded = new Map<string, string>();

// The CSS font-family for `font`, loading the face once per family and weight.
export const fontFamily = (font: Font): string => {
	const key = `${font.family}@${font.weight}`;
	if (!loaded.has(key)) {
		const loader = LOADERS[font.family];
		const family = loader
			? loader('normal', {weights: [String(font.weight)], subsets: ['latin']}).fontFamily
			: font.family;
		loaded.set(key, family);
	}
	return `'${loaded.get(key)}', ${font.fallback}`;
};
