(() => {
  const mapElement = document.querySelector("#tree-map");
  if (!mapElement) {
    return;
  }

  const messageElement = document.querySelector("[data-map-message]");
  const countElement = document.querySelector("[data-map-count]");
  const retryButton = document.querySelector("[data-map-retry]");
  const filterForm = document.querySelector(".tree-map-filters");
  const speciesFilter = document.querySelector("#map-species-filter");
  const areaFilter = document.querySelector("#map-area-filter");
  const resetButton = document.querySelector("[data-map-reset]");
  const mapCard = document.querySelector(".tree-map-card");
<<<<<<< HEAD
  const defaultCenter = [12.9716, 77.5946];
  const defaultZoom = 12;
=======
  const hasCensus = Boolean(mapElement.dataset.censusUrl);
  // With census data the map opens on Bengaluru instead of the whole world.
  const defaultCenter = hasCensus ? [12.97, 77.59] : [20, 0];
  const defaultZoom = hasCensus ? 12 : 2;
  const censusShown = () =>
    Boolean(document.querySelector("[data-census-toggle]")?.checked);
>>>>>>> 41137921996e96db70659d43f3c8f3e56b0c118d

  if (!window.L) {
    mapCard.setAttribute("aria-busy", "false");
    countElement.textContent = "Unavailable";
    messageElement.textContent =
      "The map library did not load. Check your connection; tree locations are unchanged.";
    messageElement.setAttribute("role", "alert");
    retryButton.hidden = false;
    retryButton.addEventListener("click", () => window.location.reload());
    return;
  }

  const map = L.map(mapElement, { scrollWheelZoom: false }).setView(
    defaultCenter,
    defaultZoom,
  );
  mapElement.leafletMap = map;
  const tiles = L.tileLayer(
    "https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png",
    {
      maxZoom: 19,
      attribution:
        '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap contributors</a>',
    },
  ).addTo(map);
  const markerLayer = L.markerClusterGroup
    ? L.markerClusterGroup({ showCoverageOnHover: false })
    : L.featureGroup();
  markerLayer.addTo(map);

  const sourceTypes = {
    surveyed: {
      label: "Surveyed location",
      markerClass: "marker-surveyed",
      iconClass: "bi-tree-fill",
    },
    sample: {
      label: "Sample location",
      markerClass: "marker-sample",
      iconClass: "bi-bezier2",
    },
    unverified: {
      label: "Unverified location",
      markerClass: "marker-unverified",
      iconClass: "bi-geo-alt-fill",
    },
  };

  let activeController = null;
  let tilesUnavailable = false;
  let invalidTileMessageShown = false;

  const updateMapMessage = (message, { isError = false } = {}) => {
    messageElement.textContent = message;
    messageElement.setAttribute("role", isError ? "alert" : "status");
  };

  const addPopupLine = (list, label, value) => {
    const row = document.createElement("div");
    const term = document.createElement("dt");
    const description = document.createElement("dd");
    term.textContent = label;
    description.textContent = value;
    row.append(term, description);
    list.append(row);
  };

  const createPopup = (tree, source) => {
    const popup = document.createElement("article");
    popup.className = "tree-map-popup";

    const heading = document.createElement("h3");
    heading.textContent = tree.tree_id;
    popup.append(heading);

    const sourceLabel = document.createElement("span");
    sourceLabel.className = `map-source-badge ${source.markerClass}`;
    sourceLabel.textContent = source.label;
    popup.append(sourceLabel);

    const details = document.createElement("dl");
    addPopupLine(details, "Species", tree.species_name);
    addPopupLine(details, "Scientific name", tree.scientific_name);
    addPopupLine(details, "Area", tree.area);
    addPopupLine(details, "Date recorded", tree.date_recorded);
    popup.append(details);

    const detailLink = document.createElement("a");
    detailLink.href = tree.detail_url;
    detailLink.className = "map-popup-link";
    detailLink.textContent = "View complete tree details";
    popup.append(detailLink);
    return popup;
  };

  const sourceIcon = (source) =>
    L.divIcon({
      className: "tree-map-marker-icon",
      html: `<span class="tree-map-marker ${source.markerClass}" aria-hidden="true"><i class="bi ${source.iconClass}"></i></span>`,
      iconSize: [30, 36],
      iconAnchor: [15, 34],
      popupAnchor: [0, -30],
    });

  const loadTrees = async () => {
    if (activeController) {
      activeController.abort();
    }
    activeController = new AbortController();
    const controller = activeController;
    markerLayer.clearLayers();
    const params = new URLSearchParams();
    if (speciesFilter.value) {
      params.set("species_id", speciesFilter.value);
    }
    if (areaFilter.value) {
      params.set("area_id", areaFilter.value);
    }

    mapCard.setAttribute("aria-busy", "true");
    retryButton.hidden = true;
    updateMapMessage("Loading tree locations…");
    countElement.textContent = "Loading";

    try {
      const url = new URL(mapElement.dataset.treeDataUrl, window.location.origin);
      url.search = params.toString();
      const response = await fetch(url, {
        headers: { Accept: "application/json" },
        cache: "no-store",
        signal: controller.signal,
      });
      let payload;
      try {
        payload = await response.json();
      } catch {
        throw new Error("The map service returned an unreadable response. Retry.");
      }
      if (!response.ok) {
        throw new Error(payload.error || "Tree locations could not be loaded.");
      }

      for (const tree of payload.trees) {
        const source = sourceTypes[tree.location_source] || sourceTypes.unverified;
        const marker = L.marker([tree.latitude, tree.longitude], {
          icon: sourceIcon(source),
          title: `${tree.tree_id} — ${source.label}`,
          alt: `${source.label}: tree ${tree.tree_id}`,
        });
        marker.bindPopup(createPopup(tree, source));
        markerLayer.addLayer(marker);
      }

      const total = payload.trees.length;
      countElement.textContent = `${total} ${total === 1 ? "tree" : "trees"}`;
      if (total) {
        const bounds = markerLayer.getBounds();
        if (bounds.isValid() && !censusShown()) {
          map.fitBounds(bounds, { padding: [28, 28], maxZoom: 14 });
        }
        updateMapMessage(
          tilesUnavailable
            ? `${total} ${total === 1 ? "tree is" : "trees are"} loaded, but OpenStreetMap tiles could not be reached.`
            : `${total} ${total === 1 ? "tree location is" : "tree locations are"} shown.`,
        );
      } else {
        if (!censusShown()) {
          map.setView(defaultCenter, defaultZoom);
        }
        updateMapMessage("No tree records match these filters. No locations were plotted.");
      }
    } catch (error) {
      if (error.name === "AbortError") {
        return;
      }
      console.error("Tree map data request failed:", error);
      countElement.textContent = "Unavailable";
      updateMapMessage(
        error.message || "Tree locations could not be loaded. Check the connection and retry.",
        { isError: true },
      );
      retryButton.hidden = false;
    } finally {
      if (activeController === controller) {
        mapCard.setAttribute("aria-busy", "false");
        activeController = null;
      }
    }
  };

  tiles.on("tileerror", () => {
    tilesUnavailable = true;
    if (invalidTileMessageShown) {
      return;
    }
    invalidTileMessageShown = true;
    if (countElement.textContent === "Loading") {
      updateMapMessage("OpenStreetMap tiles could not be loaded; checking tree records.");
    } else {
      updateMapMessage("Tree records are loaded, but OpenStreetMap tiles could not be reached.");
    }
  });
  tiles.on("load", () => {
    tilesUnavailable = false;
  });

  speciesFilter.addEventListener("change", loadTrees);
  areaFilter.addEventListener("change", loadTrees);
  resetButton.addEventListener("click", () => {
    speciesFilter.value = "";
    areaFilter.value = "";
    loadTrees();
  });
  retryButton.addEventListener("click", loadTrees);
  loadTrees();
})();
