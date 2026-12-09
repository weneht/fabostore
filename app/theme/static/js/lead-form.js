// Formularz leada: podsumowanie na żywo, karta „skanowanie na miejscu”, stan kroków.
// Wartości czytamy z pól formularza (bez x-model) — po błędzie walidacji zostają wartości z serwera.
// Rodzaj zgłoszenia liczymy tak jak serwis: adres lub pinezka (przy otwartej karcie) → skanowanie, inaczej wycena.
// Zwinięta karta wyłącza swój <fieldset>, więc adres i pinezka nie są wysyłane.
document.addEventListener("alpine:init", () => {
  window.Alpine.data("leadForm", (configId) => {
    const config = JSON.parse(document.getElementById(configId).textContent);

    return {
      labels: config.labels,
      scanOpen: config.scanOpen,
      hasPin: config.hasPin,
      manual: config.manual,
      materialPicked: config.materialPicked,
      sending: false,
      boatLabel: "",
      material: "",
      hasAddress: false,
      contactDone: false,
      consent: false,

      get materialLabel() {
        return config.materials[this.material] || config.labels.advise;
      },
      get boatDone() {
        return this.boatLabel !== "";
      },
      get kind() {
        return this.scanOpen && (this.hasAddress || this.hasPin) ? "scan" : "quote";
      },
      get kindLabel() {
        return this.kind === "scan" ? config.labels.scan : config.labels.quote;
      },
      get submitLabel() {
        return this.kind === "scan" ? config.labels.submitScan : config.labels.submitQuote;
      },

      init() {
        this.refresh();
      },

      refresh() {
        const elements = this.$root.elements;
        const value = (name) => (elements.namedItem(name)?.value || "").trim();
        const select = elements.namedItem("boat_model");
        if (select && select.value) {
          this.boatLabel = (select.selectedOptions[0]?.text || "").trim();
        } else {
          this.boatLabel = [value("boat_brand_name"), value("boat_model_name")].filter(Boolean).join(" ");
        }
        this.material = value("material");
        this.hasAddress = ["street", "postal_code", "city"].some((name) => value(name) !== "");
        this.contactDone = value("full_name") !== "" && (value("email") !== "" || value("phone") !== "");
        this.consent = Boolean(elements.namedItem("consent_rodo")?.checked);
      },

      toggleScan() {
        this.scanOpen = !this.scanOpen;
        // Mapa Leaflet w odkrytym kontenerze musi przeliczyć rozmiar
        if (this.scanOpen) this.$nextTick(() => window.dispatchEvent(new Event("lead-scan-open")));
      },

      // Przycisk w podsumowaniu: bez zgody przewiń do ostatniego kroku zamiast wysyłać
      submitFromSummary(event) {
        if (this.consent) return;
        event.preventDefault();
        document.getElementById("step-send").scrollIntoView({ behavior: "smooth", block: "start" });
      },
    };
  });
});
