// WYGENEROWANE z vendeck.com (~/dev/html/html-vendeck, scripts/export-fabostore.mjs) — nie edytuj ręcznie. Źródło: src/js/app.js
document.addEventListener('alpine:init', () => {
  const Alpine = window.Alpine;
  // Rozwijane menu (desktop): klik, hover, klawiatura (↓ otwiera, ↑↓ Home End, Esc zamyka)
  Alpine.data('dropdown', () => ({
    open: false,
    timer: null,
    toggle() { this.open = !this.open; },
    close(focusBtn = false) {
      if (!this.open) return;
      this.open = false;
      if (focusBtn) this.$refs.btn.focus();
    },
    openFocus() {
      this.open = true;
      // panel musi być już widoczny, żeby dało się na nim ustawić fokus
      setTimeout(() => this.$focus.within(this.$refs.panel).first(), 40);
    },
    enter() {
      if (!window.matchMedia('(hover: hover)').matches) return;
      clearTimeout(this.timer);
      this.open = true;
    },
    leave() {
      if (!window.matchMedia('(hover: hover)').matches) return;
      this.timer = setTimeout(() => (this.open = false), 180);
    },
  }));
});
