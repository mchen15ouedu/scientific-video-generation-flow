// The Python render stage's way into Remotion (media_pipeline/remotion.py runs it from the
// working copy under the data root).
//
//   node render.mjs browser
//       Download Remotion's headless Chrome into node_modules if it is not there yet.
//   node render.mjs render --composition Master --props timeline.json --public <dir>
//                          --out master.mp4 --concurrency 4 --report report.json
//       Bundle src/index.ts with <dir> as the public folder, render one composition with
//       the timeline as its props to an H.264/AAC MP4, and write a JSON report.
//
// Progress and Remotion's logs go to stdout/stderr; the caller keeps them in a log file.
import {bundle} from '@remotion/bundler';
import {ensureBrowser, renderMedia, selectComposition} from '@remotion/renderer';
import fs from 'node:fs';
import path from 'node:path';
import {fileURLToPath} from 'node:url';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const CACHE_BYTES = 512 * 1024 * 1024; // media caches default to half the free memory; cap them

const options = (argv) => {
	const found = {};
	for (let i = 0; i < argv.length; i += 2) {
		if (!argv[i].startsWith('--')) {
			throw new Error(`Expected an option, got ${argv[i]}`);
		}
		found[argv[i].slice(2)] = argv[i + 1];
	}
	return found;
};

const browser = async () => {
	const status = await ensureBrowser({logLevel: 'warn'});
	console.log(JSON.stringify({browser: status.type}));
};

const render = async (args) => {
	for (const name of ['composition', 'props', 'public', 'out', 'concurrency', 'report']) {
		if (!args[name]) {
			throw new Error(`Missing --${name}`);
		}
	}
	const started = Date.now();
	const inputProps = JSON.parse(fs.readFileSync(args.props, 'utf8'));
	const outDir = path.join(path.dirname(args.out), 'bundle');
	const serveUrl = await bundle({
		entryPoint: path.join(HERE, 'src', 'index.ts'),
		publicDir: args.public,
		outDir,
		enableCaching: true,
	});
	const composition = await selectComposition({serveUrl, id: args.composition, inputProps, logLevel: 'warn'});
	let shown = -1;
	await renderMedia({
		composition,
		serveUrl,
		inputProps,
		codec: 'h264',
		audioCodec: 'aac',
		crf: 18,
		colorSpace: 'bt709', // tagged HD colour (Remotion 5's default); 4.x's default leaves it untagged
		concurrency: Number(args.concurrency),
		offthreadVideoCacheSizeInBytes: CACHE_BYTES,
		mediaCacheSizeInBytes: CACHE_BYTES,
		outputLocation: args.out,
		overwrite: true,
		logLevel: 'warn',
		onProgress: ({progress, renderedFrames, encodedFrames}) => {
			const percent = Math.floor(progress * 100);
			if (percent !== shown && percent % 5 === 0) {
				shown = percent;
				console.log(`${percent}% (${renderedFrames} frames rendered, ${encodedFrames} encoded)`);
			}
		},
	});
	fs.rmSync(outDir, {recursive: true, force: true});
	fs.writeFileSync(
		args.report,
		JSON.stringify({
			composition: composition.id,
			width: composition.width,
			height: composition.height,
			fps: composition.fps,
			frames: composition.durationInFrames,
			seconds_taken: Math.round((Date.now() - started) / 100) / 10,
		}),
	);
};

const [command, ...rest] = process.argv.slice(2);
try {
	if (command === 'browser') {
		await browser();
	} else if (command === 'render') {
		await render(options(rest));
	} else {
		throw new Error(`Unknown command ${command}; use "browser" or "render".`);
	}
} catch (error) {
	console.error(error && error.stack ? error.stack : String(error));
	process.exit(1);
}
