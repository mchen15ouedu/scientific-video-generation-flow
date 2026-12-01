// The Graphics stage's way into Remotion for still previews (media_pipeline/remotion.py runs it
// from the working copy under the data root).
//
//   node stills.mjs --jobs stills.json --report report.json
//       Bundle src/index.ts once, then render each still listed in stills.json, a list of
//       {"composition": "Graphic", "props": {...}, "out": "seg3.shot1.16x9.png", "frame": 179},
//       to a PNG, and write a JSON report.
//
// Progress and Remotion's logs go to stdout/stderr; the caller keeps them in a log file.
import {bundle} from '@remotion/bundler';
import {renderStill, selectComposition} from '@remotion/renderer';
import fs from 'node:fs';
import path from 'node:path';
import {fileURLToPath} from 'node:url';

const HERE = path.dirname(fileURLToPath(import.meta.url));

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

const main = async (args) => {
	for (const name of ['jobs', 'report']) {
		if (!args[name]) {
			throw new Error(`Missing --${name}`);
		}
	}
	const started = Date.now();
	const jobs = JSON.parse(fs.readFileSync(args.jobs, 'utf8'));
	const outDir = path.join(path.dirname(args.jobs), 'bundle');
	const serveUrl = await bundle({entryPoint: path.join(HERE, 'src', 'index.ts'), outDir, enableCaching: true});
	for (const job of jobs) {
		const composition = await selectComposition({
			serveUrl,
			id: job.composition,
			inputProps: job.props,
			logLevel: 'warn',
		});
		await renderStill({
			composition,
			serveUrl,
			inputProps: job.props,
			output: job.out,
			frame: Math.min(job.frame, composition.durationInFrames - 1),
			imageFormat: 'png',
			overwrite: true,
			logLevel: 'warn',
		});
		console.log(`${path.basename(job.out)} (${composition.width}x${composition.height})`);
	}
	fs.rmSync(outDir, {recursive: true, force: true});
	fs.writeFileSync(
		args.report,
		JSON.stringify({stills: jobs.length, seconds_taken: Math.round((Date.now() - started) / 100) / 10}),
	);
};

try {
	await main(options(process.argv.slice(2)));
} catch (error) {
	console.error(error && error.stack ? error.stack : String(error));
	process.exit(1);
}
