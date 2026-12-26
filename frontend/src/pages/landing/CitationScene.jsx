import { useEffect, useRef, useState } from "react";
import {
	BufferGeometry,
	CanvasTexture,
	Color,
	Float32BufferAttribute,
	Fog,
	LineBasicMaterial,
	LineSegments,
	Mesh,
	MeshBasicMaterial,
	PerspectiveCamera,
	PlaneGeometry,
	QuadraticBezierCurve3,
	Raycaster,
	Scene,
	SRGBColorSpace,
	Vector2,
	Vector3,
	WebGLRenderer,
} from "three";
import data from "./citations.json";

// The 39 papers that "Attention Is All You Need" cites (Semantic Scholar,
// December 2026) as index cards filed by year, with every citation between them.

const PAPER = "#f3f3f2";
const INK = "#161616";
const MARK = "#ffdf2b";
const CARD = { width: 2.1, height: 1.32 };
const ROOT_SCALE = 1.2;
const FONT = '"Schibsted Grotesk Variable", Arial, sans-serif';

const root = { title: "Attention Is All You Need", year: 2017, isRoot: true };
const papers = [
	...data.papers.map(([title, year]) => ({ title, year })),
	root,
];
const rootIndex = papers.length - 1;
const links = [
	...data.links,
	...data.papers.map((_, i) => [rootIndex, i]), // the root cites them all
];
const years = [...new Set(data.papers.map(([, year]) => year))].sort();

function layOut() {
	const filed = {};
	return papers.map((paper) => {
		if (paper.isRoot) return new Vector3(years.length * 2.35 - 1.1, 0, 4.2);
		const column = years.indexOf(paper.year);
		const depth = (filed[column] = (filed[column] ?? -1) + 1);
		return new Vector3(column * 2.35, 0, -depth * 1.05);
	});
}

function wrap(ctx, text, width) {
	const lines = [""];
	for (const word of text.split(" ")) {
		const next = `${lines.at(-1)} ${word}`.trim();
		if (ctx.measureText(next).width > width) lines.push(word);
		else lines[lines.length - 1] = next;
	}
	return lines;
}

function cardTexture({ title, year, isRoot }, anisotropy) {
	const canvas = document.createElement("canvas");
	canvas.width = 512;
	canvas.height = 322;
	const ctx = canvas.getContext("2d");
	ctx.fillStyle = isRoot ? MARK : "#ffffff";
	ctx.fillRect(0, 0, 512, 322);
	ctx.strokeStyle = isRoot ? INK : "#a3a39f";
	ctx.lineWidth = isRoot ? 8 : 5;
	ctx.strokeRect(0, 0, 512, 322);
	ctx.fillStyle = INK;
	ctx.font = `700 42px ${FONT}`;
	ctx.fillText(year, 28, 58);
	ctx.font = `600 ${isRoot ? 52 : 38}px ${FONT}`;
	wrap(ctx, title, 456)
		.slice(0, 4)
		.forEach((line, i) => ctx.fillText(line, 28, 122 + i * (isRoot ? 58 : 46)));
	const texture = new CanvasTexture(canvas);
	texture.colorSpace = SRGBColorSpace;
	texture.anisotropy = anisotropy;
	return texture;
}

const cardTop = (i, positions) =>
	positions[i]
		.clone()
		.setY(CARD.height * (i === rootIndex ? ROOT_SCALE : 1));

function lineGeometry(pairs, positions) {
	const points = [];
	for (const [a, b] of pairs) {
		const from = cardTop(a, positions);
		const to = cardTop(b, positions);
		const top = from
			.clone()
			.lerp(to, 0.5)
			.setY(CARD.height + 0.3 + from.distanceTo(to) * 0.17);
		const curve = new QuadraticBezierCurve3(from, top, to).getPoints(20);
		for (let i = 0; i < curve.length - 1; i++) {
			points.push(...curve[i].toArray(), ...curve[i + 1].toArray());
		}
	}
	return new BufferGeometry().setAttribute(
		"position",
		new Float32BufferAttribute(points, 3),
	);
}

function createScene(canvas, onHover) {
	const still = matchMedia("(prefers-reduced-motion: reduce)").matches;
	const renderer = new WebGLRenderer({ canvas, antialias: true, alpha: true });
	renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
	const scene = new Scene();
	scene.fog = new Fog(new Color(PAPER), 20, 44);
	const camera = new PerspectiveCamera(24, 1, 0.1, 100);
	const target = new Vector3();

	const positions = layOut();
	const plane = new PlaneGeometry(CARD.width, CARD.height).translate(
		0,
		CARD.height / 2,
		0,
	);
	// ponytail: one mesh per card, 40 draw calls; instance them past a few hundred
	const cards = papers.map((paper, i) => {
		const material = new MeshBasicMaterial({
			map: cardTexture(paper, renderer.capabilities.getMaxAnisotropy()),
		});
		const mesh = new Mesh(plane, material);
		mesh.position.copy(positions[i]);
		mesh.rotation.x = -0.1;
		if (paper.isRoot) mesh.scale.setScalar(ROOT_SCALE);
		scene.add(mesh);
		return mesh;
	});

	const quiet = new LineSegments(
		lineGeometry(data.links, positions),
		new LineBasicMaterial({ color: "#8d8d89", transparent: true, opacity: 0.4 }),
	);
	const fromRoot = new LineSegments(
		lineGeometry(links.slice(data.links.length), positions),
		new LineBasicMaterial({ color: INK, transparent: true, opacity: 0.45 }),
	);
	const active = new LineSegments(
		new BufferGeometry(),
		new LineBasicMaterial({ color: INK }),
	);
	scene.add(quiet, fromRoot, active);

	// Cards rise in year order once, then each lifts as the pointer riffles past
	const order = positions.map((p) => p.x * 26 - p.z * 40);
	const lift = papers.map(() => 0);
	const start = performance.now();
	const pointer = new Vector2(9, 9);
	const raycaster = new Raycaster();
	const screen = new Vector3();
	let tilt = 0;
	let hovered = null;
	let frame = 0;
	let last = start;

	const hover = (index) => {
		if (index === hovered) return;
		hovered = index;
		active.geometry.dispose();
		active.geometry = lineGeometry(
			index === null ? [] : links.filter((link) => link.includes(index)),
			positions,
		);
		quiet.material.opacity = index === null ? 0.4 : 0.12;
		fromRoot.material.opacity = index === null ? 0.45 : 0.1;
		if (index === null) return onHover(null);
		onHover({
			...papers[index],
			cites: links.filter(([from]) => from === index).length,
			citedBy: links.filter(([, to]) => to === index).length,
		});
	};

	const draw = (now) => {
		const delta = Math.min((now - last) / 1000, 0.05);
		last = now;
		const elapsed = now - start;
		const ease = 1 - Math.exp(-delta * 14);
		let moving = false;

		const aimed = still || Math.abs(pointer.x) > 1 ? 0 : pointer.x * 0.5;
		tilt += (aimed - tilt) * ease * 0.4;
		if (Math.abs(aimed - tilt) > 0.002) moving = true;
		camera.position.x = camera.userData.x + tilt;
		camera.lookAt(target);
		camera.updateMatrixWorld();

		cards.forEach((card, i) => {
			const t = still ? 1 : Math.min(Math.max((elapsed - order[i]) / 700, 0), 1);
			const risen = 1 - (1 - t) ** 4;
			if (t < 1) moving = true;
			screen.copy(positions[i]).setY(0.9).project(camera);
			const distance = Math.hypot(
				(screen.x - pointer.x) * camera.aspect,
				screen.y - pointer.y,
			);
			const wanted = still ? 0 : 0.34 * Math.max(0, 1 - distance / 0.42) ** 2;
			lift[i] += (wanted - lift[i]) * ease;
			if (Math.abs(wanted - lift[i]) > 0.002) moving = true;
			card.position.y = lift[i] - (1 - risen) * 0.9;
			card.material.opacity = risen;
			card.material.transparent = t < 1;
			card.visible = t > 0;
		});
		const linked = still ? 1 : Math.min(Math.max((elapsed - 500) / 900, 0), 1);
		quiet.geometry.setDrawRange(0, Math.floor(data.links.length * linked) * 40);
		fromRoot.geometry.setDrawRange(0, Math.floor(39 * linked) * 40);
		if (linked < 1) moving = true;

		renderer.render(scene, camera);
		// Asleep until the pointer moves or the size changes
		frame = moving ? requestAnimationFrame(draw) : 0;
	};
	const wake = () => {
		if (frame) return;
		last = performance.now();
		frame = requestAnimationFrame(draw);
	};

	const resize = new ResizeObserver(([entry]) => {
		const { width, height } = entry.contentRect;
		if (!width || !height) return;
		renderer.setSize(width, height, false);
		camera.aspect = width / height;
		const end = positions[rootIndex].x + CARD.width / 2;
		// The wider the screen, the further back it reaches
		const shown = width < 700 ? 9.8 : width < 1000 ? 17 : 23.6;
		const reach =
			shown / 2 / Math.tan((camera.fov * Math.PI) / 360) / camera.aspect;
		target.set(end - shown / 2 + (width < 700 ? 1.5 : 2.5), width < 700 ? 0.9 : 2.7, 0);
		camera.userData.x = target.x + (width < 700 ? 0.6 : 1.6);
		camera.position.set(camera.userData.x, reach * 0.36 + 1, reach * 0.95);
		scene.fog.near = reach * 0.95;
		scene.fog.far = reach * 1.7;
		camera.updateProjectionMatrix();
		wake();
	});
	resize.observe(canvas.parentElement);

	const box = canvas.parentElement;
	const move = (event) => {
		const rect = canvas.getBoundingClientRect();
		pointer.set(
			((event.clientX - rect.left) / rect.width) * 2 - 1,
			1 - ((event.clientY - rect.top) / rect.height) * 2,
		);
		raycaster.setFromCamera(pointer, camera);
		const hit = raycaster.intersectObjects(cards)[0];
		hover(hit ? cards.indexOf(hit.object) : null);
		wake();
	};
	const leave = () => {
		pointer.set(9, 9);
		hover(null);
		wake();
	};
	box.addEventListener("pointermove", move);
	box.addEventListener("pointerdown", move);
	box.addEventListener("pointerleave", leave);

	return () => {
		cancelAnimationFrame(frame);
		resize.disconnect();
		box.removeEventListener("pointermove", move);
		box.removeEventListener("pointerdown", move);
		box.removeEventListener("pointerleave", leave);
		cards.forEach((card) => {
			card.material.map.dispose();
			card.material.dispose();
		});
		[quiet, fromRoot, active].forEach((lines) => {
			lines.geometry.dispose();
			lines.material.dispose();
		});
		plane.dispose();
		renderer.dispose();
	};
}

export default function CitationScene() {
	const canvasRef = useRef(null);
	const [paper, setPaper] = useState(null);
	const [failed, setFailed] = useState(false);

	useEffect(() => {
		let destroy;
		let gone = false;
		// The titles are drawn into textures, so the font must be there first
		document.fonts.load(`600 38px ${FONT}`).finally(() => {
			if (gone) return;
			try {
				destroy = createScene(canvasRef.current, setPaper);
			} catch {
				setFailed(true); // no WebGL
			}
		});
		return () => {
			gone = true;
			destroy?.();
		};
	}, []);

	if (failed) {
		return (
			<img
				src="/citations.webp"
				alt=""
				className="absolute inset-0 size-full object-cover object-right-bottom"
			/>
		);
	}

	return (
		<>
			<canvas ref={canvasRef} className="absolute inset-0 size-full" />
			{paper && (
				<div className="pointer-events-none absolute bottom-4 left-4 max-w-xs rounded-lg bg-foreground px-4 py-3 text-sm text-background md:top-0 md:right-8 md:bottom-auto md:left-auto">
					<p className="font-semibold">{paper.title}</p>
					<p className="text-background/75">
						{paper.year}, cites {paper.cites} and is cited by {paper.citedBy} of
						these papers
					</p>
				</div>
			)}
		</>
	);
}
