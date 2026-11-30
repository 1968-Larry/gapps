/*
 * Year wheel for the deadlines page: a zoomable sunburst drawn as plain SVG
 * (no chart library).
 *
 *   rings, inside out: quarter -> month -> control area -> item
 *
 * Quarters and months always take a fixed share of the circle, like a
 * calendar; inside a month the areas share the space by number of items.
 * Click a quarter, month or area to zoom in, the centre to zoom out, an item
 * to open it.
 *
 *   YearWheel.render(element, {
 *     year: 2026, today: "2026-11-30",
 *     rows: [...],                       // deadline rows with planned_end
 *     areaOf: row => "Access control",   // area ring label
 *     areaColor: area => "#4e79a7",
 *     itemColor: row => "#e15759",       // colour of the outer ring
 *     itemLabel: row => "...", itemInfo: row => "...",
 *     onOpen: row => {...},              // click on an item
 *     onHover: text => {...},            // text of the hovered arc ("" on leave)
 *   })
 *
 * Calling render again on the same element keeps the zoom when the focused
 * quarter/month/area still exists.
 */
(function () {
	const NS = "http://www.w3.org/2000/svg"
	const SIZE = 800
	const RINGS = 4          // rings visible at the same time
	const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
	const MONTH_NAMES = ["January", "February", "March", "April", "May", "June", "July",
		"August", "September", "October", "November", "December"]
	const QUARTER_COLORS = ["#7f9fd8", "#86c07a", "#f0a77e", "#a8adb5"]
	const DURATION = 550

	function el(name, attrs, parent) {
		const node = document.createElementNS(NS, name)
		for (const k in attrs || {}) node.setAttribute(k, attrs[k])
		if (parent) parent.appendChild(node)
		return node
	}

	// lighter version of a #rrggbb colour (amount 0..1 towards white)
	function tint(hex, amount) {
		const n = parseInt(hex.slice(1), 16)
		const mix = c => Math.round(c + (255 - c) * amount)
		const r = mix(n >> 16), g = mix((n >> 8) & 255), b = mix(n & 255)
		return "#" + ((1 << 24) | (r << 16) | (g << 8) | b).toString(16).slice(1)
	}

	function build(opts) {
		const year = opts.year
		const root = {key: "y", depth: 0, label: String(year), title: String(year), x0: 0, x1: 1, children: []}
		for (let q = 0; q < 4; q++) {
			const quarter = {
				key: "q" + q, depth: 1, label: "Q" + (q + 1), title: "Q" + (q + 1) + " " + year,
				color: QUARTER_COLORS[q], x0: q / 4, x1: (q + 1) / 4, parent: root, children: [], count: 0, overdue: 0,
			}
			root.children.push(quarter)
			for (let m = q * 3; m < q * 3 + 3; m++) {
				quarter.children.push({
					key: "m" + m, depth: 2, month: m, label: MONTHS[m], title: MONTH_NAMES[m] + " " + year,
					color: tint(QUARTER_COLORS[q], 0.45), x0: m / 12, x1: (m + 1) / 12,
					parent: quarter, children: [], rows: [], count: 0, overdue: 0,
				})
			}
		}
		const months = root.children.flatMap(q => q.children)
		for (const row of opts.rows) {
			if (!row.planned_end || parseInt(row.planned_end.slice(0, 4)) !== year) continue
			months[parseInt(row.planned_end.slice(5, 7)) - 1].rows.push(row)
		}
		for (const month of months) {
			const byArea = {}
			for (const row of month.rows) {
				const area = opts.areaOf(row)
				;(byArea[area] = byArea[area] || []).push(row)
			}
			const areas = Object.keys(byArea).sort((a, b) => a.localeCompare(b, undefined, {numeric: true}))
			const total = month.rows.length
			let x = month.x0
			const width = month.x1 - month.x0
			for (const name of areas) {
				const rows = byArea[name].sort((a, b) => a.planned_end.localeCompare(b.planned_end))
				const area = {
					key: month.key + "|" + name, depth: 3, label: name, title: name + " (" + MONTH_NAMES[month.month] + ")",
					color: opts.areaColor(name), x0: x, x1: x + width * rows.length / total,
					parent: month, children: [], count: rows.length,
					overdue: rows.filter(r => r.status === "overdue").length,
				}
				x = area.x1
				const step = (area.x1 - area.x0) / rows.length
				rows.forEach((row, i) => area.children.push({
					key: area.key + "|" + row.kind + row.id, depth: 4, row: row,
					label: opts.itemLabel(row), color: opts.itemColor(row),
					x0: area.x0 + i * step, x1: area.x0 + (i + 1) * step, parent: area, children: [],
				}))
				month.children.push(area)
			}
			month.count = total
			month.overdue = month.rows.filter(r => r.status === "overdue").length
			month.parent.count += month.count
			month.parent.overdue += month.overdue
		}
		root.count = months.reduce((n, m) => n + m.count, 0)
		const all = []
		const walk = node => { all.push(node); node.children.forEach(walk) }
		walk(root)
		return {root: root, nodes: all}
	}

	// position of a node when zoomed to focus: angles 0..1 and ring number
	function target(node, focus) {
		const span = focus.x1 - focus.x0
		const clamp = v => Math.max(0, Math.min(1, v))
		return {
			a0: clamp((node.x0 - focus.x0) / span),
			a1: clamp((node.x1 - focus.x0) / span),
			ring: node.depth - focus.depth,
		}
	}

	function visible(p) {
		return p.ring >= 1 && p.ring <= RINGS && p.a1 > p.a0
	}

	function arcPath(a0, a1, r0, r1) {
		const pad = Math.min(0.002, (a1 - a0) / 4)
		const t0 = (a0 + pad) * 2 * Math.PI, t1 = (a1 - pad) * 2 * Math.PI
		const pt = (r, t) => [(r * Math.sin(t)).toFixed(2), (-r * Math.cos(t)).toFixed(2)]
		const large = t1 - t0 > Math.PI ? 1 : 0
		if (t1 - t0 >= 2 * Math.PI - 0.0001) {
			// full ring: two half arcs
			const m = t0 + Math.PI
			return ["M", pt(r1, t0), "A", r1, r1, 0, 1, 1, pt(r1, m), "A", r1, r1, 0, 1, 1, pt(r1, t0),
				"M", pt(r0, t0), "A", r0, r0, 0, 1, 0, pt(r0, m), "A", r0, r0, 0, 1, 0, pt(r0, t0), "Z"].flat().join(" ")
		}
		return ["M", pt(r1, t0), "A", r1, r1, 0, large, 1, pt(r1, t1), "L", pt(r0, t1),
			"A", r0, r0, 0, large, 0, pt(r0, t0), "Z"].flat().join(" ")
	}

	function render(container, opts) {
		const previous = container._wheel
		const tree = build(opts)
		// ring width: the visible rings (and the centre) fill the circle at every zoom level
		const ringFor = node => SIZE / 2 / (Math.min(RINGS, 4 - node.depth) + 1)
		let ring
		const radius = p => [p.ring * ring, (p.ring + 1) * ring - 1]

		// keep the zoom when the same quarter/month/area is still there
		let focus = tree.root
		if (previous && previous.year === opts.year) {
			focus = tree.nodes.find(n => n.key === previous.focusKey && n.depth < 4) || tree.root
		}

		container.textContent = ""
		const svg = el("svg", {
			viewBox: [-SIZE / 2, -SIZE / 2, SIZE, SIZE].join(" "),
			class: "year-wheel", role: "img", "aria-label": "Year wheel " + opts.year,
			style: "width:100%; max-width:760px; height:auto; display:block; margin:0 auto; font: 12px sans-serif;",
		}, container)
		const arcs = el("g", {}, svg)
		const labels = el("g", {"pointer-events": "none", "text-anchor": "middle"}, svg)
		const marker = el("g", {"pointer-events": "none"}, svg)

		ring = ringFor(focus)
		const state = {year: opts.year, focusKey: focus.key, nodes: tree.nodes}
		container._wheel = state

		const info = node => {
			if (node.row) return opts.itemInfo(node.row)
			const n = node.count || 0
			let text = node.title + ": " + n + (n === 1 ? " item" : " items")
			if (node.overdue) text += ", " + node.overdue + " overdue"
			return text
		}

		const paths = new Map()
		for (const node of tree.nodes) {
			if (!node.depth) continue
			node.current = target(node, focus)
			const path = el("path", {fill: node.color, stroke: "#ffffff", "stroke-width": 1}, arcs)
			path.style.cursor = node.row || node.children.length ? "pointer" : "default"
			path.addEventListener("click", () => node.row ? opts.onOpen(node.row) : (node.children.length && zoom(node)))
			path.addEventListener("mouseenter", () => { path.setAttribute("fill-opacity", 0.8); opts.onHover(info(node)) })
			path.addEventListener("mouseleave", () => { path.setAttribute("fill-opacity", 1); opts.onHover("") })
			const title = el("title", {}, path)
			title.textContent = info(node)
			paths.set(node, path)
		}

		// centre: current focus, click to zoom out
		const centre = el("g", {style: "cursor:pointer"}, svg)
		const hole = el("circle", {r: ring - 2, fill: "transparent"}, centre)
		const centreTitle = el("text", {"text-anchor": "middle", dy: "-0.2em", "font-weight": "bold", "font-size": 18, fill: "currentColor"}, centre)
		const centreSub = el("text", {"text-anchor": "middle", dy: "1.2em", "font-size": 11, fill: "currentColor", opacity: 0.6}, centre)
		centre.addEventListener("click", () => focus.parent && zoom(focus.parent))

		function draw() {
			labels.textContent = ""
			for (const [node, path] of paths) {
				const p = node.current
				if (!visible(p)) { path.setAttribute("d", ""); path.style.display = "none"; continue }
				path.style.display = ""
				const [r0, r1] = radius(p)
				path.setAttribute("d", arcPath(p.a0, p.a1, r0, r1))
				// label along the radius when the arc is wide enough for a line of text
				const mid = (r0 + r1) / 2
				if ((p.a1 - p.a0) * 2 * Math.PI * mid < 13) continue
				const maxChars = Math.floor((r1 - r0 - 8) / 6.2)
				let text = node.label
				if (node.depth > 2 && text.length > maxChars) text = text.slice(0, Math.max(1, maxChars - 1)) + "…"
				const deg = (p.a0 + p.a1) / 2 * 360
				const flip = deg > 180 ? 180 : 0
				const t = el("text", {
					transform: `rotate(${deg - 90}) translate(${mid},0) rotate(${flip})`,
					dy: "0.35em", fill: "#1f2937", "font-size": node.depth <= 2 ? 14 : 11,
					"font-weight": node.depth <= 2 ? "bold" : "normal",
				}, labels)
				t.textContent = text
			}
			hole.setAttribute("r", ring - 2)
			centreTitle.textContent = focus.title
			centreSub.textContent = focus.parent ? "click to zoom out" : (tree.root.count + (tree.root.count === 1 ? " item" : " items"))
			drawToday()
		}

		// line from the centre at today's date
		function drawToday() {
			marker.textContent = ""
			if (!opts.today || parseInt(opts.today.slice(0, 4)) !== opts.year) return
			const m = parseInt(opts.today.slice(5, 7)) - 1
			const d = parseInt(opts.today.slice(8, 10))
			const days = new Date(opts.year, m + 1, 0).getDate()
			const x = (m + (d - 0.5) / days) / 12
			if (x < focus.x0 || x > focus.x1) return
			const a = (x - focus.x0) / (focus.x1 - focus.x0) * 2 * Math.PI
			const r0 = ring * 0.9, r1 = SIZE / 2 - 2
			el("line", {
				x1: r0 * Math.sin(a), y1: -r0 * Math.cos(a), x2: r1 * Math.sin(a), y2: -r1 * Math.cos(a),
				stroke: "#dc2626", "stroke-width": 2, "stroke-dasharray": "6 3",
			}, marker)
			const label = el("text", {
				x: (r1 - 4) * Math.sin(a), y: -(r1 - 4) * Math.cos(a) - 4,
				fill: "#dc2626", "font-size": 11, "font-weight": "bold",
				"text-anchor": Math.sin(a) < 0 ? "start" : "end",
			}, marker)
			label.textContent = "Today"
		}

		let animation = null
		function zoom(node) {
			focus = node
			state.focusKey = node.key
			const from = new Map(), to = new Map()
			for (const n of paths.keys()) {
				from.set(n, n.current)
				to.set(n, target(n, node))
			}
			const ringFrom = ring, ringTo = ringFor(node)
			const start = performance.now()
			if (animation) cancelAnimationFrame(animation)
			const ease = t => t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2
			const step = now => {
				const t = Math.min(1, (now - start) / DURATION)
				const k = ease(t)
				ring = ringFrom + (ringTo - ringFrom) * k
				for (const n of paths.keys()) {
					const a = from.get(n), b = to.get(n)
					n.current = {a0: a.a0 + (b.a0 - a.a0) * k, a1: a.a1 + (b.a1 - a.a1) * k, ring: t < 1 ? a.ring + (b.ring - a.ring) * k : b.ring}
				}
				drawFrame(t === 1)
				animation = t < 1 ? requestAnimationFrame(step) : null
			}
			animation = requestAnimationFrame(step)
		}

		// during the animation rings may be fractional: draw arcs only, labels at the end
		function drawFrame(last) {
			if (last) return draw()
			labels.textContent = ""
			marker.textContent = ""
			for (const [n, path] of paths) {
				const p = n.current
				if (p.ring < 0.999 || (p.ring + 1) * ring > SIZE / 2 + 1 || p.a1 <= p.a0) { path.style.display = "none"; continue }
				path.style.display = ""
				const [r0, r1] = radius(p)
				path.setAttribute("d", arcPath(p.a0, p.a1, r0, r1))
			}
		}

		draw()
	}

	window.YearWheel = {render: render, tint: tint}
})()
