// Wybór miejsca łodzi: mapa OpenStreetMap (Leaflet) + pinezka + lokalizacja GPS telefonu.
// Obiekty Leaflet trzymamy poza danymi Alpine — proxy reaktywności psuje ich działanie.
document.addEventListener("alpine:init", () => {
  window.Alpine.data("locationPicker", (configId) => {
    const config = JSON.parse(document.getElementById(configId).textContent);
    const t = config.messages;
    let map = null;
    let marker = null;
    let accuracyCircle = null;

    const round6 = (value) => Math.round(value * 1e6) / 1e6;

    return {
      lat: config.lat,
      lng: config.lng,
      source: config.source || "none",
      accuracy: config.accuracy,
      locating: false,
      error: "",

      get hasPin() {
        return this.lat !== null && this.lng !== null;
      },

      get statusText() {
        if (!this.hasPin) return t.hint;
        if (this.source === "gps" && this.accuracy) return t.gps.replace("%(m)s", Math.round(this.accuracy));
        return t.pin;
      },

      init() {
        const icon = window.L.icon({
          iconUrl: config.icons.icon,
          iconRetinaUrl: config.icons.icon2x,
          shadowUrl: config.icons.shadow,
          iconSize: [25, 41],
          iconAnchor: [12, 41],
          shadowSize: [41, 41],
        });

        map = window.L.map(this.$refs.map, { scrollWheelZoom: false, tapHold: false }).setView(
          this.hasPin ? [this.lat, this.lng] : config.center,
          this.hasPin ? 16 : config.zoom,
        );
        window.L.tileLayer(config.tileUrl, {
          maxZoom: 19,
          attribution: config.attribution,
          // OSM wymaga nagłówka Referer (domena serwisu)
          referrerPolicy: "strict-origin-when-cross-origin",
        }).addTo(map);

        marker = window.L.marker(config.center, { icon, draggable: true, autoPan: true });
        marker.on("dragend", () => {
          const position = marker.getLatLng();
          this.setPin(position.lat, position.lng, "pin");
        });
        map.on("click", (event) => this.setPin(event.latlng.lat, event.latlng.lng, "pin"));

        if (this.hasPin) this.setPin(this.lat, this.lng, this.source, this.accuracy, false);

        // Mapa w ukrytym/przeskalowanym kontenerze — przelicz rozmiar po wyrenderowaniu
        setTimeout(() => map.invalidateSize(), 200);
        window.addEventListener("lead-scan-open", () => setTimeout(() => map.invalidateSize(), 50));
        // Formularz leada liczy rodzaj zgłoszenia (pinezka → skanowanie)
        this.$watch("lat", () => this.$dispatch("pin-change", { hasPin: this.hasPin }));
      },

      setPin(lat, lng, source, accuracy = null, pan = true) {
        this.lat = round6(lat);
        this.lng = round6(lng);
        this.source = source;
        this.accuracy = source === "gps" ? accuracy : null;
        this.error = "";
        marker.setLatLng([this.lat, this.lng]);
        if (!map.hasLayer(marker)) marker.addTo(map);
        if (accuracyCircle) {
          accuracyCircle.remove();
          accuracyCircle = null;
        }
        if (this.accuracy) {
          accuracyCircle = window.L.circle([this.lat, this.lng], {
            // Kolor z tokenu marki (sky) — bez wpisanego HEX
            radius: this.accuracy, color: getComputedStyle(document.documentElement).getPropertyValue("--color-brand").trim(), weight: 1, fillOpacity: 0.15,
          }).addTo(map);
        }
        if (pan) map.setView([this.lat, this.lng], Math.max(map.getZoom(), 16));
      },

      clearPin() {
        this.lat = this.lng = this.accuracy = null;
        this.source = "none";
        if (marker) marker.remove();
        if (accuracyCircle) {
          accuracyCircle.remove();
          accuracyCircle = null;
        }
      },

      locate() {
        if (!("geolocation" in navigator)) {
          this.error = t.unsupported;
          return;
        }
        this.locating = true;
        this.error = "";
        navigator.geolocation.getCurrentPosition(
          (position) => {
            this.locating = false;
            this.setPin(position.coords.latitude, position.coords.longitude, "gps", position.coords.accuracy);
          },
          (failure) => {
            this.locating = false;
            this.error = failure.code === failure.PERMISSION_DENIED ? t.denied : t.failed;
          },
          { enableHighAccuracy: true, timeout: 15000, maximumAge: 60000 },
        );
      },
    };
  });
});
