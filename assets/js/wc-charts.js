// Small shared helpers for the interactive post charts (weeks 2-5). Needs d3 loaded first.
window.WC = (function () {
  const COLORS = {
    pink: "#ff2e9c", magenta: "#c400ff", cyan: "#00e5ff", yellow: "#ffe14d", text: "#fdf1fb",
    dim: "#cba8c9", panel: "#1c0722", bg: "#120014", grid: "#3a1f3f", border: "#4a2450",
  };

  // Strip Wikipedia disambiguation suffixes that only add noise in a tooltip.
  const short = n => n.replace(/ \((character|Marvel Comics|comics|Marvel)\)$/, "");

  // Tooltip bound to a positioned card. parts: [{text, strong, dim, list, color}]
  function tooltip(card, tip) {
    function move(ev) {
      const r = card.getBoundingClientRect();
      let x = ev.clientX - r.left + 14;
      if (x > r.width - 320) x = ev.clientX - r.left - 330;
      tip.style.left = Math.max(4, x) + "px";
      tip.style.top = (ev.clientY - r.top + 10) + "px";
    }
    function show(ev, parts) {
      tip.hidden = false; tip.innerHTML = "";
      parts.forEach((p, i) => {
        const el = document.createElement(p.strong ? "strong" : "span");
        el.textContent = p.text;
        if (p.dim) el.style.color = "var(--text-dim)";
        if (p.color) el.style.color = p.color;
        if (p.list) el.className = "tt-list";
        tip.appendChild(el);
        if (i < parts.length - 1 && !p.list) tip.appendChild(document.createElement("br"));
      });
      move(ev);
    }
    return { show, move, hide: () => { tip.hidden = true; } };
  }

  // Replace a chart card with its static PNG when data or d3 fails to load.
  function fallback(card, src, alt) {
    card.innerHTML = "";
    const p = document.createElement("p");
    p.style.cssText = "color:var(--text-dim);font-size:.85rem;margin:0 0 12px;";
    p.textContent = "Couldn't load the interactive chart — showing the static version instead.";
    const img = document.createElement("img");
    img.src = src; img.alt = alt;
    img.style.cssText = "max-width:100%;border-radius:14px;border:1px solid var(--border);";
    card.appendChild(p); card.appendChild(img);
  }

  // Axis + label boilerplate used by every panel.
  function axes(g, x, y, w, h, xLabel, yLabel, opts = {}) {
    g.append("g").attr("class", "degree-axis").attr("transform", `translate(0,${h})`)
      .call(d3.axisBottom(x).ticks(opts.xTicks || 5, opts.xFormat).tickSizeOuter(0));
    g.append("g").attr("class", "degree-axis")
      .call(d3.axisLeft(y).ticks(opts.yTicks || 5, opts.yFormat).tickSizeOuter(0));
    g.append("text").attr("class", "degree-axislabel").attr("x", w / 2).attr("y", h + 34)
      .attr("text-anchor", "middle").text(xLabel);
    g.append("text").attr("class", "degree-axislabel").attr("transform", "rotate(-90)")
      .attr("x", -h / 2).attr("y", -(opts.yLabelOffset || 38)).attr("text-anchor", "middle").text(yLabel);
  }

  function gridY(g, y, w, ticks) {
    g.append("g").selectAll("line").data(y.ticks(ticks || 5)).join("line")
      .attr("x1", 0).attr("x2", w).attr("y1", d => y(d)).attr("y2", d => y(d))
      .attr("stroke", COLORS.grid).attr("stroke-width", .5);
  }

  return { COLORS, short, tooltip, fallback, axes, gridY };
})();
