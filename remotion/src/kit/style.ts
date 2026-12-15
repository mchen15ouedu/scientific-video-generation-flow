// The look every scene shares (spec 50): flat cartoon drawings with one thick dark outline and
// soft pastel fills, a hand-lettered font, and a few strong colours for what the narration points
// at. Scenes take their colours from here, so the channel looks like one channel.
import {loadFont} from '@remotion/google-fonts/PatrickHand';

export const HAND = loadFont('normal', {weights: ['400'], subsets: ['latin']}).fontFamily; // OFL-1.1

export const INK = '#2E2A28'; // every outline and every label
export const SW = 7; // the outline weight, at 1080 px tall; thinner lines inside shapes use 3 to 4

export const PALETTE = {
	sky: '#D6ECF7',
	cloud: '#FFFFFF',
	sea: '#86C1E6',
	seaDeep: '#5E9FD0',
	grass: '#A8D08D',
	soil: ['#E6C690', '#D4AA74', '#BE8F5E', '#A57A4E'],
	sand: '#F1DCA7',
	mud: '#9C7B5B',
	stone: '#B9B4AC',
	concrete: '#C9C6C0',
	wood: '#B5835A',
	steel: '#8E99A6',
	rust: '#B5552B',
	white: '#FFFFFF',
	paper: '#FFF8E7',
	// what the narration points at
	blue: '#3F88D6',
	orange: '#E07A3F',
	red: '#D64545',
	green: '#4FA36B',
	yellow: '#FFD84D',
	purple: '#8C6BC2',
	// building fronts, in the order a city uses them
	buildings: ['#F4DDA8', '#BFD8EC', '#EDB8A6', '#D5CBEB', '#F6E7CA', '#C9E2C0', '#F2C9D4'],
	window: '#FFF6D5',
};
