// The kit's worked example (and the Studio's sample): P001's Reveal, "Here's a twist: about half
// of that isn't the sea at all. It's the land sinking, about 1.6 millimeters a year. So it's not
// just the sea coming up; it's the land going down." It lays itself out for 16:9 and 9:16, and
// every change happens on a spoken word, with a fallback time for a word not found.
import React from 'react';
import {
	Arrow,
	Bang,
	Card,
	City,
	Cloud,
	Figure,
	Ground,
	INK,
	Label,
	NotToScale,
	PALETTE,
	Pop,
	Question,
	Sea,
	type SceneProps,
	Stage,
	SW,
	Tag,
	useScene,
} from '../kit';

export const SampleScene: React.FC<SceneProps> = (props) => {
	const s = useScene(props);
	const {W, H, portrait} = s;
	const twist = s.at('twist', 0.7);
	const half = s.at('half', 1.6);
	const notSea = s.at('sea', 3.3);
	const sinking = s.at('land sinking', 5.6);
	const rate = s.at('about', 7.3, 2);
	const so = s.at('so', 8.7);
	const seaUp = s.at('sea coming up', 9.9);
	const landDown = s.at('land going down', 11.7);

	// Layout: the ground's surface, the seawall, the water; a Short keeps it above the captions.
	const top = portrait ? H * 0.3 : H * 0.555;
	const cardY = portrait ? s.safe.top + 64 : H * 0.12;
	const edge = portrait ? W * 0.62 : W * 0.583;
	const sea0 = top + 120;
	const rise = 56; // px for each half of the rise: drawn bigger than life, so it says so

	const seaRise = rise * s.ease(half + 0.1, 1.4);
	const landDrop = rise * s.settle(sinking - 0.15);
	const glow = s.t > sinking ? 0.55 + 0.45 * Math.sin((s.t - sinking) * 7.5) : 0;
	const surprised = s.t > sinking - 0.1;
	const figureX = edge - 58;
	const arrowX = portrait ? W * 0.3 : W * 0.29;
	const seaX = portrait ? W * 0.79 : W * 0.855;

	return (
		<Stage
			scene={s}
			push={1.06}
			focus={[edge - W * 0.05, top + 40]}
			fixed={<NotToScale x={portrait ? s.safe.left : W - 28} y={portrait ? s.safe.bottom : H - 26}
				anchor={portrait ? 'start' : 'end'} />}
		>
			<Cloud scene={s} x={W * 0.17} y={portrait ? H * 0.12 : H * 0.16} />
			<Cloud scene={s} x={W * 0.76} y={portrait ? H * 0.14 : H * 0.23} scale={0.8} drift={6} />
			<Sea scene={s} level={sea0 - seaRise} left={edge} right={W + 200} />

			{/* The ground, the city, the seawall and the tide gauge on it: all of it sinks. */}
			<g transform={`translate(0 ${landDrop})`}>
				<Ground top={top} left={-40} right={edge} />
				<City left={portrait ? 40 : W * 0.078} right={edge - 110} base={top} seed={3} high={portrait ? 220 : 400} />
				<rect x={edge - 14} y={top - 12} width={28} height={H} fill={PALETTE.stone} stroke={INK} strokeWidth={SW - 1} />
				<rect x={edge + 36} y={top - 180} width={40} height={560} rx={4} fill={PALETTE.white} stroke={INK} strokeWidth={SW - 2} />
				{Array.from({length: 21}, (_, i) => top - 160 + i * 26).map((y, i) => (
					<line key={y} x1={edge + 36} x2={edge + 36 + (i % 2 === 0 ? 26 : 14)} y1={y} y2={y} stroke={INK} strokeWidth={3} />
				))}
				<line x1={edge + 28} x2={edge + 84} y1={sea0} y2={sea0} stroke={PALETTE.red} strokeWidth={6} />
				<Figure x={figureX} base={top} mood={surprised ? 'surprised' : 'smile'} arms={surprised ? 'up' : 'down'} look={1}
					jump={34 * s.bump(twist, 0.45)} lean={surprised ? 7 * Math.sin((s.t - sinking) * 14) * Math.max(0, 1 - (s.t - sinking) / 1.2) : 0} />
				<Pop scene={s} at={twist} out={twist + 1.4} x={figureX} y={top - 200}>
					<Bang x={figureX} y={top - 180} />
				</Pop>
			</g>

			{/* Water over the foot of the gauge. */}
			<rect x={edge + 14} y={sea0 - seaRise} width={90} height={H} fill={PALETTE.sea} opacity={0.6} />

			{/* How far the water has climbed the gauge: the sea's part, then the land's. */}
			<g transform={`translate(0 ${landDrop})`}>
				<rect x={edge + 94} y={sea0 - 2 * rise} width={44} height={rise} fill="none" stroke={INK} strokeWidth={4}
					strokeDasharray="10 8" opacity={s.pop(notSea + 0.2, 14)} />
				<rect x={edge + 94} y={sea0 - seaRise} width={44} height={seaRise} fill={PALETTE.blue} stroke={INK} strokeWidth={4} />
				{landDrop > 1 ? (
					<rect x={edge + 94} y={sea0 - seaRise - landDrop} width={44} height={landDrop} fill={PALETTE.orange} stroke={INK} strokeWidth={4} />
				) : null}
				<Pop scene={s} at={notSea} out={sinking - 0.1} x={arrowX} y={top + 200}>
					<Question x={arrowX} y={top + 270} size={230} />
				</Pop>
				<Arrow x={arrowX} y={top + 90} length={210} direction="down" color={PALETTE.orange}
					grow={s.pop(sinking - 0.1, 13) * (1 + 0.14 * s.bump(landDown, 0.7))} glow={glow} />
				<Pop scene={s} at={sinking} x={arrowX + 90} y={top + 200}>
					<Label x={arrowX + 90} y={top + 200} size={78} anchor="start">land</Label>
				</Pop>
				<Pop scene={s} at={rate} x={arrowX + 140} y={top + (portrait ? 360 : 330)}>
					<Tag x={arrowX + 140} y={top + (portrait ? 360 : 330)} text="1.6 mm a year" />
				</Pop>
			</g>

			<Arrow x={seaX} y={sea0 + 290} length={200} direction="up" color={PALETTE.blue}
				grow={s.pop(half + 0.1, 13) * (1 + 0.14 * s.bump(seaUp, 0.7))} />
			<Pop scene={s} at={half + 0.1} x={seaX} y={sea0 + 150}>
				<Label x={portrait ? seaX : seaX + 90} y={portrait ? sea0 + 330 : sea0 + 180} size={78} anchor={portrait ? 'middle' : 'start'}>sea</Label>
			</Pop>

			{/* The Reveal in four words. */}
			<Pop scene={s} at={so} x={W / 2} y={cardY}>
				<Card x={W / 2} y={cardY} w={680} h={128} />
				<g opacity={s.pop(seaUp - 0.05)}>
					<Label x={W / 2 - 200} y={cardY + 22} size={68}>sea</Label>
					<Arrow x={W / 2 - 110} y={cardY + 34} length={70} direction="up" width={20} color={PALETTE.blue} />
				</g>
				<g opacity={s.pop(landDown - 0.05)}>
					<Label x={W / 2} y={cardY + 22} size={68}>+</Label>
					<Label x={W / 2 + 120} y={cardY + 22} size={68}>land</Label>
					<Arrow x={W / 2 + 220} y={cardY - 36} length={70} direction="down" width={20} color={PALETTE.orange} />
				</g>
			</Pop>
		</Stage>
	);
};

export default SampleScene;
