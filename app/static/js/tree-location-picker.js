(() => {
  const mapElement = document.querySelector("#tree-location-picker");
  if (!mapElement) {
    return;
  }

  const latitudeInput = document.getElementById(
    mapElement.dataset.latitudeInput,
  );
  const longitudeInput = document.getElementById(
    mapElement.dataset.longitudeInput,
  );
  const status = document.querySelector("#location-picker-status");

  if (!latitudeInput || !longitudeInput) {
    status.textContent = "Coordinate inputs were not found; enter coordinates manually.";
    status.setAttribute("role", "alert");
    return;
  }
  if (!window.L) {
    status.textContent =
      "The map library did not load. Enter latitude and longitude manually.";
    status.setAttribute("role", "alert");
    return;
  }

  const map = L.map(mapElement, { scrollWheelZoom: false });
  const tiles = L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
    maxZoom: 19,
    attribution:
      '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap contributors</a>',
  }).addTo(map);

  let marker = null;

  const readCoordinates = () => {
    if (!latitudeInput.value.trim() || !longitudeInput.value.trim()) {
      return null;
    }
    const latitude = Number(latitudeInput.value);
    const longitude = Number(longitudeInput.value);
    if (
      !Number.isFinite(latitude) ||
      !Number.isFinite(longitude) ||
      latitude < -90 ||
      latitude > 90 ||
      longitude < -180 ||
      longitude > 180
    ) {
      return null;
    }
    return [latitude, longitude];
  };

  const displayCoordinates = (coordinates, { pan = false } = {}) => {
    if (!coordinates) {
      if (marker) {
        map.removeLayer(marker);
        marker = null;
      }
      status.textContent =
        "Select a point on the map or enter valid coordinates in the fields above.";
      return;
    }
    if (marker) {
      marker.setLatLng(coordinates);
    } else {
      marker = L.marker(coordinates, { draggable: true }).addTo(map);
      marker.on("dragend", () => {
        const location = marker.getLatLng();
        latitudeInput.value = location.lat.toFixed(6);
        longitudeInput.value = location.lng.toFixed(6);
        status.textContent = `Location selected: ${latitudeInput.value}, ${longitudeInput.value}.`;
      });
    }
    if (pan) {
      map.panTo(coordinates);
    }
    status.textContent = `Selected coordinates: ${coordinates[0].toFixed(6)}, ${coordinates[1].toFixed(6)}.`;
  };

  const existingCoordinates = readCoordinates();
  if (existingCoordinates) {
    map.setView(existingCoordinates, 14);
    displayCoordinates(existingCoordinates);
  } else {
    map.setView([12.9716, 77.5946], 12);
    displayCoordinates(null);
  }

  map.on("click", (event) => {
    const { lat, lng } = event.latlng;
    latitudeInput.value = lat.toFixed(6);
    longitudeInput.value = lng.toFixed(6);
    latitudeInput.dispatchEvent(new Event("input", { bubbles: true }));
    longitudeInput.dispatchEvent(new Event("input", { bubbles: true }));
    displayCoordinates([lat, lng]);
  });

  const syncFromInputs = () => {
    displayCoordinates(readCoordinates(), { pan: true });
  };
  latitudeInput.addEventListener("change", syncFromInputs);
  longitudeInput.addEventListener("change", syncFromInputs);
  latitudeInput.addEventListener("input", syncFromInputs);
  longitudeInput.addEventListener("input", syncFromInputs);

  tiles.on("tileerror", () => {
    status.textContent =
      "OpenStreetMap tiles could not be loaded. You can still enter coordinates manually.";
    status.setAttribute("role", "alert");
  });
})();
