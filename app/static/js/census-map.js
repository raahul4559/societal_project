(() => {
  const mapElement = document.querySelector("#tree-map");
  const map = mapElement?.leafletMap;
  if (!map || !mapElement.dataset.censusUrl) {
    return;
  }

  const toggle = document.querySelector("[data-census-toggle]");
  const speciesFilter = document.querySelector("#census-species-filter");
  const wardFilter = document.querySelector("#census-ward-filter");
  const statusElement = document.querySelector("[data-census-status]");
  const layer = L.layerGroup().addTo(map);
  const renderer = L.canvas();
  const statusLabels = { 0: "Complaint raised", 1: "Tree" };
  let activeController = null;

  const clamp = (value, limit) => Math.max(-limit, Math.min(limit, value));
  const plural = (count) =>
    `${count.toLocaleString()} census ${count === 1 ? "tree" : "trees"}`;
  const shortCount = (count) =>
    count < 1000 ? String(count) : `${Math.round(count / 1000)}k`;

  const popupContent = (tree) => {
    const popup = document.createElement("article");
    popup.className = "tree-map-popup";
    const heading = document.createElement("h3");
    heading.textContent = tree.tree_id;
    const details = document.createElement("dl");
    for (const [label, value] of [
      ["Species", tree.species_name],
      ["Ward", tree.ward],
      ["Status", statusLabels[tree.status] || "Not recorded"],
      ["Source", "BBMP tree census, July 2026"],
    ]) {
      const row = document.createElement("div");
      const term = document.createElement("dt");
      const description = document.createElement("dd");
      term.textContent = label;
      description.textContent = value;
      row.append(term, description);
      details.append(row);
    }
    popup.append(heading, details);
    return popup;
  };

  const drawCluster = (cluster) => {
    const size = 26 + Math.min(20, Math.log10(cluster.count) * 6);
    const marker = L.marker([cluster.latitude, cluster.longitude], {
      icon: L.divIcon({
        className: "census-cluster",
        html: shortCount(cluster.count),
        iconSize: [size, size],
      }),
      title: plural(cluster.count),
    });
    marker.on("click", () =>
      map.setView(marker.getLatLng(), Math.min(19, map.getZoom() + 2)),
    );
    layer.addLayer(marker);
  };

  const drawTree = (tree) => {
    const marker = L.circleMarker([tree.latitude, tree.longitude], {
      renderer,
      radius: 6,
      color: "#fff",
      weight: 1.5,
      fillColor: tree.status === 0 ? "#b9853f" : "#356b52",
      fillOpacity: 0.95,
    });
    // The popup belongs to the map, so it survives the reload after panning.
    marker.on("click", () =>
      L.popup({ minWidth: 250 }).setLatLng(marker.getLatLng()).setContent(popupContent(tree)).openOn(map),
    );
    layer.addLayer(marker);
  };

  const load = async () => {
    activeController?.abort();
    if (!toggle.checked) {
      layer.clearLayers();
      statusElement.textContent = "Census layer hidden.";
      return;
    }

    const bounds = map.getBounds();
    const view = {
      west: clamp(bounds.getWest(), 180),
      south: clamp(bounds.getSouth(), 90),
      east: clamp(bounds.getEast(), 180),
      north: clamp(bounds.getNorth(), 90),
    };
    if (view.west >= view.east || view.south >= view.north) {
      layer.clearLayers();
      statusElement.textContent = "No census trees in this view.";
      return;
    }

    const params = new URLSearchParams(view);
    params.set("zoom", clamp(Math.round(map.getZoom()), 19));
    if (speciesFilter.value) {
      params.set("species", speciesFilter.value);
    }
    if (wardFilter.value) {
      params.set("ward", wardFilter.value);
    }

    const controller = new AbortController();
    activeController = controller;
    statusElement.textContent = "Loading census trees…";
    try {
      const response = await fetch(`${mapElement.dataset.censusUrl}?${params}`, {
        headers: { Accept: "application/json" },
        signal: controller.signal,
      });
      if (!response.ok) {
        throw new Error(`Census request failed with status ${response.status}`);
      }
      const data = await response.json();
      layer.clearLayers();
      data.items.forEach(data.mode === "points" ? drawTree : drawCluster);
      statusElement.textContent = data.total
        ? `${plural(data.total)} in this view.`
        : "No census trees in this view.";
    } catch (error) {
      if (error.name !== "AbortError") {
        console.error(error);
        statusElement.textContent =
          "Census trees could not be loaded. Move the map to try again.";
      }
    }
  };

  map.on("moveend", load);
  toggle.addEventListener("change", load);
  speciesFilter.addEventListener("change", load);
  wardFilter.addEventListener("change", load);
  load();
})();
