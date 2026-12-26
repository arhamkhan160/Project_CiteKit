import { useEffect, useRef, useState } from "react";
import {
	BoxGeometry,
	BufferGeometry,
	CanvasTexture,
	Color,
	DirectionalLight,
	Float32BufferAttribute,
	Group,
	HemisphereLight,
	IcosahedronGeometry,
	InstancedMesh,
	LineBasicMaterial,
	LineSegments,
	Mesh,
	Matrix4,
	MeshBasicMaterial,
	MeshLambertMaterial,
	PerspectiveCamera,
	PlaneGeometry,
	Scene,
	SRGBColorSpace,
	Vector2,
	Vector3,
	WebGLRenderer,
} from "three";
import { shortAuthors } from "@/lib/utils";
import data from "./citations.json";
import demo from "./demo.json";

// One pinned stage, four scroll steps: 0 a network of paper networks, then
// 1 ranked results, 2 a quoted page and 3 a review draft, which grow out of it.
// Papers, links, results, quotes and review are real data.

const INK = "#0c0c0c";
const TEXT = "#f1f1ee";
const GREY = "#8f8f8b";
const FACE = "#242424";
const EDGE = "#4d4d4d";
const MARK = "#ffdf2b";
const FONT = '"Schibsted Grotesk Variable", Arial, sans-serif';
const CARD = [2.1, 1.32, 0.07];
const PAGE = [3.7, 4.7, 0.07];
const HEIGHT = 10; // world units from the top to the bottom of the stage
const DISTANCE = 23.5;

// "Attention Is All You Need" (kind 0), the 39 papers it cites (kind 1), and
// some of the papers those cite in turn (kind 2), from Semantic Scholar in
// December 2026. Positions come from a force layout computed beforehand.
const papers = data.papers.map(([title, year, kind, ...at]) => ({
	title,
	year,
	kind,
	at,
}));
const links = data.links;
const linksOf = papers.map(() => []);
links.forEach(([from, to], i) => {
	linksOf[from].push(i);
	linksOf[to].push(i);
});
const RADIUS = [0.27, 0.1, 0.042];
const RESULTS = demo.results.length;

/* Drawing */

function wrap(ctx, text, width) {
	const lines = [""];
	for (const word of text.split(" ")) {
		const next = `${lines.at(-1)} ${word}`.trim();
		if (ctx.measureText(next).width > width) lines.push(word);
		else lines[lines.length - 1] = next;
	}
	return lines;
}

function drawing(width, height, fill, paint) {
	const canvas = document.createElement("canvas");
	canvas.width = width;
	canvas.height = height;
	const ctx = canvas.getContext("2d");
	ctx.fillStyle = fill;
	ctx.fillRect(0, 0, width, height);
	paint(ctx);
	if (fill !== MARK) {
		ctx.strokeStyle = EDGE;
		ctx.lineWidth = width / 110;
		ctx.strokeRect(0, 0, width, height);
	}
	const texture = new CanvasTexture(canvas);
	texture.colorSpace = SRGBColorSpace;
	texture.anisotropy = 8;
	return texture;
}

function text(ctx, value, x, y, { size, weight = 400, color = TEXT, width, max = 9, line = 1.25 }) {
	ctx.font = `${weight} ${size}px ${FONT}`;
	ctx.fillStyle = color;
	const lines = width ? wrap(ctx, value, width) : [String(value)];
	lines
		.slice(0, max)
		.forEach((part, i) =>
			ctx.fillText(
				i === max - 1 && lines.length > max ? `${part}…` : part,
				x,
				y + i * size * line,
			),
		);
	return y + Math.min(lines.length, max) * size * line;
}

const paperFace = ({ title, year }) =>
	drawing(512, 322, MARK, (ctx) => {
		text(ctx, year, 28, 62, { size: 44, weight: 700, color: INK });
		text(ctx, title, 28, 130, { size: 50, weight: 600, color: INK, width: 456 });
	});

const resultFace = (result) =>
	drawing(1024, 644, FACE, (ctx) => {
		text(ctx, result.score, 48, 128, { size: 104, weight: 800, color: MARK });
		const next = text(ctx, result.title, 270, 88, {
			size: 50,
			weight: 600,
			width: 690,
			max: 4,
		});
		text(ctx, `${shortAuthors(result.author)}, ${result.year}`, 270, next + 16, {
			size: 36,
			color: GREY,
		});
		text(ctx, result.critic_reasoning, 270, next + 86, {
			size: 40,
			width: 690,
			max: 3,
		});
	});

const sourceFace = (paper, number) =>
	drawing(1024, 644, FACE, (ctx) => {
		ctx.fillStyle = MARK;
		ctx.fillRect(48, 48, 116, 116);
		text(ctx, number, 84, 134, { size: 82, weight: 800, color: INK });
		text(ctx, paper.title, 210, 104, { size: 62, weight: 600, width: 750, max: 6 });
	});

// Page 7 of the paper. Returns the page and one yellow strip per quoted line.
function quotedPage() {
	const strips = [];
	const page = drawing(1000, 1270, "#1b1b1b", (ctx) => {
		const bars = (y, widths) => {
			ctx.fillStyle = "#343434";
			widths.forEach((width, i) => ctx.fillRect(90, y + i * 38, width, 14));
			return y + widths.length * 38;
		};
		bars(90, [820, 790, 820, 480]);
		text(ctx, "5.2 Hardware and Schedule", 90, 310, { size: 42, weight: 700 });
		let y = 385;
		demo.answer.quotes.forEach(({ quote }, i) => {
			ctx.font = `600 46px ${FONT}`;
			for (const line of wrap(ctx, quote, 800)) {
				const width = ctx.measureText(line).width + 24;
				text(ctx, line, 90, y, { size: 46, weight: 600 });
				strips.push({
					x: 78,
					y: y - 48,
					width,
					height: 64,
					texture: drawing(Math.ceil(width), 64, MARK, (strip) =>
						text(strip, line, 12, 48, { size: 46, weight: 600, color: INK }),
					),
				});
				y += 66;
			}
			y = bars(y, i === 2 ? [820, 760, 810, 420] : [820, 700]) + 58;
		});
		text(ctx, demo.answer.quotes[0].page, 486, 1215, { size: 36, color: GREY });
	});
	return { page, strips };
}

const reviewPage = () =>
	drawing(1000, 1270, "#1b1b1b", (ctx) => {
		let y = 94;
		let section;
		for (const statement of demo.review.statements) {
			if (statement.section !== section) {
				section = statement.section;
				y = text(ctx, section, 80, y + 14, { size: 44, weight: 700, color: GREY }) + 8;
			}
			y = text(ctx, statement.text, 80, y, { size: 36, width: 840, max: 5, line: 1.28 });
			const label = `[${statement.papers.join(", ")}]`;
			ctx.font = `800 37px ${FONT}`;
			y += 6;
			const width = ctx.measureText(label).width + 24;
			ctx.fillStyle = MARK;
			ctx.fillRect(80, y - 37, width, 50);
			text(ctx, label, 92, y, { size: 37, weight: 800, color: INK });
			y += 72;
		}
	});

/* Formations. A pose is [x, y, z, rotateX, rotateY, rotateZ, scale, opacity] */

function formations(width, narrow) {
	const fit = narrow ? 1 : Math.min(width / 16.5, 1);
	// Text sits on the left of a wide stage and on top of a narrow one
	const cx = narrow ? 0 : width * 0.21;
	const cy = narrow ? -0.75 : 0.25;
	const pageScale = narrow ? 1.08 : 1.58 * fit;
	const core = narrow ? [0, -1.3, 0] : [width * 0.2, 0.1, 0];
	// Cards grow out of the network and shrink back into it
	const inside = (turn) => [...core, 0, turn, 0, 0.1, 0];

	const card = (rank) => {
		const ranked = [
			cx + rank * (narrow ? 0.03 : 0.12 * fit),
			cy + (narrow ? rank * 0.82 - 1.2 : (rank * 1.12 - 2) * fit),
			-rank * 1.1,
			-0.16,
			Math.PI + (narrow ? 0 : 0.2),
			0,
			narrow ? 1.95 : 2.7 * fit,
			1,
		];
		const source = rank - 1; // results 2 to 5 are the review's papers 1 to 4
		const review = narrow
			? [-1.68 + source * 1.12, 1.75, 0, 0, Math.PI * 2, 0, 0.5, 1]
			: [
					cx - (3.25 - (source % 2) * 0.2) * fit,
					cy + (2.6 - source * 1.72) * fit,
					0.8,
					0,
					Math.PI * 2 + 0.3,
					0,
					1.02 * fit,
					1,
				];
		return [
			inside(0),
			ranked,
			inside(Math.PI),
			source < 0 ? inside(Math.PI) : review,
		];
	};
	const root = [
		inside(-1.2),
		inside(-1.2),
		narrow
			? [-1.3, cy + 2.35, 1, 0, 0.3, 0.05, 0.75, 1]
			: [cx - 2.75 * fit, cy + 3 * fit, 1.6, 0, 0.3, 0.05, 1.12 * fit, 1],
		inside(1.2),
	];
	const sheet = (own, turn) =>
		[0, 1, 2, 3].map((step) =>
			step === own
				? [
						cx + (narrow ? 0 : 0.95 * fit),
						cy - (narrow ? (own === 3 ? 0.65 : 0.3) : 0),
						0,
						0,
						turn,
						0,
						narrow && own === 3 ? 0.98 : pageScale,
						1,
					]
				: inside(step < own ? -1.4 : 1.4),
		);
	// The network steps back behind the cards. Same eight numbers as a card.
	const size = narrow ? 2.25 : 4.5 * fit;
	const behind = (turn) => [core[0], core[1], -9, 0.25, turn, 0, size * 1.75, 0.2];
	const network = [
		[...core, 0.12, 0, 0, size, 1],
		behind(1.1),
		behind(2.2),
		behind(3.3),
	];
	return [
		...demo.results.map((_, rank) => card(rank)),
		root,
		sheet(2, narrow ? -0.12 : -0.26),
		sheet(3, narrow ? -0.1 : -0.22),
		network,
	];
}

function createScene(canvas, onHover) {
	const still = matchMedia("(prefers-reduced-motion: reduce)").matches;
	const renderer = new WebGLRenderer({ canvas, antialias: true, alpha: true });
	renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
	const scene = new Scene();
	const camera = new PerspectiveCamera(24, 1, 1, 60);
	const light = new DirectionalLight("#ffffff", 1.5);
	light.position.set(-3, 5, 9);
	const stage = new Group();
	scene.add(new HemisphereLight("#ffffff", "#a5a5a1", 2.3), light, stage);

	const trash = [];
	const keep = (thing) => {
		trash.push(thing);
		return thing;
	};
	const cardBox = keep(new BoxGeometry(...CARD));
	const pageBox = keep(new BoxGeometry(...PAGE));
	const box = (geometry, front, back, edge) => {
		const paint = (options) => keep(new MeshLambertMaterial({ transparent: true, ...options }));
		const side = paint({ color: edge });
		return new Mesh(geometry, [
			side,
			side,
			side,
			side,
			paint({ map: keep(front) }),
			back ? paint({ map: keep(back) }) : side,
		]);
	};

	const { page, strips } = quotedPage();
	const meshes = [
		...demo.results.map((result, rank) => {
			const source = demo.review.papers[rank - 1];
			return box(
				cardBox,
				source ? sourceFace(source, rank) : resultFace(result),
				resultFace(result),
				EDGE,
			);
		}),
		box(cardBox, paperFace(papers[0]), null, "#b89c00"),
		box(pageBox, page, null, EDGE),
		box(pageBox, reviewPage(), null, EDGE),
	];
	stage.add(...meshes);
	const pageMesh = meshes[RESULTS + 1];
	const unit = PAGE[0] / 1000;
	const marks = strips.map((strip) => {
		const mark = new Mesh(
			keep(
				new PlaneGeometry(strip.width * unit, strip.height * unit).translate(
					(strip.width * unit) / 2,
					0,
					0,
				),
			),
			keep(new MeshBasicMaterial({ map: keep(strip.texture) })),
		);
		mark.position.set(
			strip.x * unit - PAGE[0] / 2,
			PAGE[1] / 2 - (strip.y + strip.height / 2) * unit,
			PAGE[2] / 2 + 0.012,
		);
		pageMesh.add(mark);
		return mark;
	});

	/* The network: one mesh for all dots, one for all lines */
	const network = new Group();
	stage.add(network);
	const dotShape = keep(new IcosahedronGeometry(1, 2));
	const dotPaint = keep(new MeshLambertMaterial({ transparent: true }));
	const dots = keep(new InstancedMesh(dotShape, dotPaint, papers.length));
	const matrix = new Matrix4();
	const tint = new Color();
	const DOT = [MARK, "#d6d6d2", "#7a7a76"];
	const places = papers.map(({ at }) => new Vector3(...at));
	const placeDot = (i, grow = 1) => {
		// Dots keep their world size, whatever the network's scale
		const radius = (RADIUS[papers[i].kind] * grow) / 4.5;
		matrix.makeScale(radius, radius, radius).setPosition(places[i]);
		dots.setMatrixAt(i, matrix);
	};
	const paintDots = (lit) => {
		papers.forEach(({ kind }, i) => {
			placeDot(i, lit?.has(i) ? (kind === 2 ? 2 : 1.35) : 1);
			dots.setColorAt(i, tint.set(lit?.has(i) ? MARK : DOT[kind]));
		});
		dots.instanceMatrix.needsUpdate = true;
		dots.instanceColor.needsUpdate = true;
	};
	paintDots();
	const lineMesh = (indexes, paint) =>
		new LineSegments(
			new BufferGeometry().setAttribute(
				"position",
				new Float32BufferAttribute(
					indexes.flatMap((i) => links[i].flatMap((end) => papers[end].at)),
					3,
				),
			),
			paint,
		);
	const greyLine = keep(new LineBasicMaterial({ color: "#8a8a86", transparent: true, depthWrite: false }));
	const faintLine = keep(new LineBasicMaterial({ color: "#8a8a86", transparent: true, depthWrite: false }));
	const trunkLine = keep(new LineBasicMaterial({ color: MARK, transparent: true, depthWrite: false }));
	const litLine = keep(new LineBasicMaterial({ color: MARK, transparent: true, depthWrite: false }));
	const every = links.map((_, i) => i);
	// Links inside a paper's own network are plain, those between networks faint
	const inner = ([, to]) => papers[to].kind === 2 && linksOf[to].length === 1;
	const web = lineMesh(
		every.filter((i) => links[i][0] !== 0 && !inner(links[i])),
		faintLine,
	);
	const local = lineMesh(every.filter((i) => inner(links[i])), greyLine);
	const trunks = lineMesh(every.filter((i) => links[i][0] === 0), trunkLine);
	const lit = lineMesh([], litLine);
	network.add(dots, web, local, trunks, lit);

	// Packets run along the links, as traffic does between networks
	const packets = keep(
		new InstancedMesh(dotShape, keep(new MeshBasicMaterial({ color: MARK })), 60),
	);
	packets.frustumCulled = false;
	dots.frustumCulled = false;
	dots.renderOrder = -1; // lines go over the dots
	network.add(packets);
	const flights = [];
	const send = (link, from, start) => {
		if (flights.length < packets.instanceMatrix.count) flights.push({ link, from, start });
	};

	let poses = formations(16, false);
	const items = [...meshes, network].map((mesh, i) => ({
		mesh,
		isNetwork: i === meshes.length,
		now: null, // set on the first frame: the network starts small and turned
		speed: new Array(8).fill(0),
		step: 0,
		next: 0,
		due: 0,
	}));
	const rest = { y: 0 };
	let step = 0;
	let give = 0;
	let clicked = 0;
	let hovered = null;
	let turn = 0;
	let nextPacket = 0;
	let busyUntil = performance.now() + 20000;
	let frame = 0;
	let last = performance.now();
	const pointer = new Vector2(9, 9);
	const look = new Vector2();
	const spot = new Vector3();

	const hover = (index) => {
		if (index === hovered) return;
		hovered = index;
		canvas.style.cursor = index === null ? "" : "pointer";
		const mine = index === null ? [] : linksOf[index];
		const near = index !== null && new Set([index, ...mine.flatMap((i) => links[i])]);
		paintDots(near || undefined);
		lit.geometry.dispose();
		lit.geometry = lineMesh(mine, litLine).geometry;
		if (index === null) return onHover(null);
		const cites = mine.filter((i) => links[i][0] === index).length;
		onHover({ ...papers[index], cites, citedBy: mine.length - cites });
	};
	// The dot under the pointer, or the nearest one within reach
	const nearest = (rect, reach) => {
		let best = null;
		let least = reach;
		places.forEach((place, i) => {
			network.localToWorld(spot.copy(place)).project(camera);
			const distance =
				Math.hypot(
					((spot.x - pointer.x) * rect.width) / 2,
					((spot.y - pointer.y) * rect.height) / 2,
				) - [16, 6, 0][papers[i].kind];
			if (distance < least) [best, least] = [i, distance];
		});
		return best;
	};

	// A spring with a small overshoot: 0.45 s, bounce 0.25
	const STIFF = (2 * Math.PI) / 0.45;
	const spring = (value, speed, target, delta) => {
		const next =
			speed + (STIFF * STIFF * (target - value) - 1.5 * STIFF * speed) * delta;
		return [value + next * delta, next];
	};

	const draw = (now) => {
		const delta = Math.min((now - last) / 1000, 0.04);
		last = now;
		let moving = false;

		items.forEach((item, i) => {
			if (item.next !== item.step) {
				if (now >= item.due) item.step = item.next;
				else moving = true;
			}
			const target = poses[i][item.step];
			if (still) item.now = [...target];
			else if (!item.now) {
				item.now = [...target];
				if (item.isNetwork) {
					item.now[4] -= 1.6;
					item.now[6] *= 0.45;
					item.now[7] = 0;
				}
			}
			if (!still) {
				for (let part = 0; part < 2; part++) {
					for (let k = 0; k < 8; k++) {
						[item.now[k], item.speed[k]] = spring(
							item.now[k],
							item.speed[k],
							target[k],
							delta / 2,
						);
						if (
							Math.abs(target[k] - item.now[k]) > 0.0015 ||
							Math.abs(item.speed[k]) > 0.01
						)
							moving = true;
					}
				}
			}
			const [x, y, z, rx, ry, rz, scale, opacity] = item.now;
			const { mesh } = item;
			mesh.position.set(x, y, z);
			mesh.rotation.set(rx, ry + (item.isNetwork ? turn : 0), rz);
			mesh.scale.setScalar(scale);
			mesh.visible = opacity > 0.02;
			if (item.isNetwork) {
				const calm = hovered === null ? 1 : 0.4;
				dotPaint.opacity = Math.min(Math.max(opacity, 0), 1);
				greyLine.opacity = Math.max(opacity, 0) * 0.6 * calm;
				faintLine.opacity = Math.max(opacity, 0) * 0.15 * calm;
				trunkLine.opacity = Math.max(opacity, 0) * 0.42 * calm;
				return;
			}
			mesh.material.forEach((material) => {
				material.opacity = Math.min(Math.max(opacity, 0), 1);
			});
		});

		// The highlighter runs over the quotes once the page has landed
		marks.forEach((mark, i) => {
			const t = still ? 1 : Math.min(Math.max((now - clicked - 420 - i * 130) / 260, 0), 1);
			const drawn = step === 2 ? 1 - (1 - t) ** 3 : 0;
			if (step === 2 && t < 1) moving = true;
			mark.visible = drawn > 0;
			mark.scale.x = Math.max(drawn, 0.001);
			mark.material.map.repeat.x = Math.max(drawn, 0.001);
		});

		// Slow turn and traffic, until nobody has touched the page for a while
		if (!still && step === 0 && now < busyUntil) {
			moving = true;
			if (hovered === null) turn += delta * 0.07;
			if (now > nextPacket) {
				const link = Math.floor(Math.random() * links.length);
				send(link, links[link][Math.round(Math.random())], now);
				nextPacket = now + 90;
			}
		}
		for (let i = flights.length - 1; i >= 0; i--)
			if (now - flights[i].start > 900 || step !== 0) flights.splice(i, 1);
		flights.forEach(({ link, from, start }, i) => {
			const [a, b] = links[link];
			const t = Math.max((now - start) / 900, 0);
			const eased = t * t * (3 - 2 * t);
			spot.copy(places[from]).lerp(places[from === a ? b : a], eased);
			const radius = (0.05 * Math.sin(Math.PI * t)) / 4.5;
			packets.setMatrixAt(i, matrix.makeScale(radius, radius, radius).setPosition(spot));
		});
		packets.count = flights.length;
		packets.instanceMatrix.needsUpdate = true;
		if (flights.length) moving = true;

		// The stage leans with the scroll until the next step clicks in
		const ease = 1 - Math.exp(-delta * 18);
		const aim = still
			? [0, 0]
			: [give * -0.13 - (Math.abs(pointer.y) > 1 ? 0 : pointer.y * 0.02), Math.abs(pointer.x) > 1 ? 0 : pointer.x * 0.06];
		look.x += (aim[0] - look.x) * ease;
		look.y += (aim[1] - look.y) * ease;
		if (Math.abs(aim[0] - look.x) + Math.abs(aim[1] - look.y) > 0.0008) moving = true;
		stage.rotation.set(look.x, look.y, 0);
		stage.position.y = rest.y + look.x * -3;

		renderer.render(scene, camera);
		// Asleep until the page scrolls, the pointer moves or the size changes
		frame = moving ? requestAnimationFrame(draw) : 0;
	};
	// Built now, so that no step stutters while a shader compiles
	renderer.compile(scene, camera);

	const wake = () => {
		busyUntil = performance.now() + 20000;
		if (frame) return;
		last = performance.now();
		frame = requestAnimationFrame(draw);
	};

	const parent = canvas.parentElement;
	const resize = new ResizeObserver(([entry]) => {
		const { width, height } = entry.contentRect;
		if (!width || !height) return;
		renderer.setSize(width, height, false);
		camera.aspect = width / height;
		camera.position.z = DISTANCE;
		camera.updateProjectionMatrix();
		const narrow = !matchMedia(
			"(min-width: 48rem) and (min-aspect-ratio: 1)",
		).matches;
		poses = formations(HEIGHT * camera.aspect, narrow);
		// On a small phone the text needs more of the height
		const small = narrow && height < 660;
		rest.y = small ? -0.95 : 0;
		stage.scale.setScalar(small ? 0.8 : 1);
		wake();
	});
	resize.observe(parent);

	const pick = (event) => {
		const rect = canvas.getBoundingClientRect();
		pointer.set(
			((event.clientX - rect.left) / rect.width) * 2 - 1,
			1 - ((event.clientY - rect.top) / rect.height) * 2,
		);
		if (step === 0) hover(nearest(rect, event.pointerType === "touch" ? 26 : 14));
		wake();
	};
	const press = (event) => {
		pick(event);
		// A pressed paper sends a packet down each of its links
		if (step !== 0 || hovered === null || still) return;
		const now = performance.now();
		linksOf[hovered].forEach((link, i) => send(link, hovered, now + i * 12));
	};
	const leave = () => {
		pointer.set(9, 9);
		hover(null);
		wake();
	};
	parent.addEventListener("pointermove", pick);
	parent.addEventListener("click", press);
	parent.addEventListener("pointerleave", leave);

	return {
		scroll(nextStep, nextGive) {
			give = nextGive;
			if (nextStep !== step) {
				step = nextStep;
				clicked = performance.now();
				hover(null);
				items.forEach((item, i) => {
					item.next = step;
					item.due = still || item.isNetwork ? 0 : clicked + 40 + (i < RESULTS ? i * 36 : 0);
				});
			}
			wake();
		},
		destroy() {
			cancelAnimationFrame(frame);
			resize.disconnect();
			parent.removeEventListener("pointermove", pick);
			parent.removeEventListener("click", press);
			parent.removeEventListener("pointerleave", leave);
			[web, local, trunks, lit].forEach((mesh) => mesh.geometry.dispose());
			trash.forEach((thing) => thing.dispose());
			renderer.dispose();
		},
	};
}

export default function CitationScene({ control, onFail }) {
	const canvasRef = useRef(null);
	const [paper, setPaper] = useState(null);

	useEffect(() => {
		let scene;
		let gone = false;
		// The text is drawn into textures, so the font must be there first
		document.fonts.load(`600 38px ${FONT}`).finally(() => {
			if (gone) return;
			try {
				scene = createScene(canvasRef.current, setPaper);
				control.current = scene.scroll;
				dispatchEvent(new Event("scroll")); // the page may already be scrolled
			} catch {
				onFail(); // no WebGL
			}
		});
		return () => {
			gone = true;
			control.current = null;
			scene?.destroy();
		};
	}, [control, onFail]);

	return (
		<>
			<canvas ref={canvasRef} className="absolute inset-0 size-full" />
			{paper && (
				<div className="pointer-events-none absolute top-6 right-5 max-w-72 rounded-md bg-mark px-3.5 py-2.5 text-sm text-ink max-md:hidden md:right-8">
					<p className="font-semibold">{paper.title}</p>
					<p>
						{paper.year}. Here it cites {paper.cites} and is cited by{" "}
						{paper.citedBy}.
					</p>
				</div>
			)}
		</>
	);
}
