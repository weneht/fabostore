// Zdjęcia leada: przeciągnij i upuść (komputer), aparat lub galeria (telefon), podgląd, usuwanie.
// Lista plików trzymana w komponencie i synchronizowana do <input type="file"> przez DataTransfer,
// więc formularz wysyła się zwykłym POST-em (bez JS-owego uploadu).
document.addEventListener("alpine:init", () => {
  window.Alpine.data("photoDrop", (configId) => {
    const options = JSON.parse(document.getElementById(configId).textContent);
    const isImage = (file) => file.type.startsWith("image/") || /\.(heic|heif)$/i.test(file.name);
    const canPreview = (file) => /^image\/(jpe?g|png|webp|gif|avif)$/.test(file.type);
    const fileKey = (file) => `${file.name}:${file.size}:${file.lastModified}`;
    let files = [];

    return {
      items: [],
      dragging: false,
      error: "",

      get countText() {
        return options.messages.count.replace("%(count)s", this.items.length).replace("%(max)s", options.max);
      },

      add(fileList) {
        this.error = "";
        const incoming = Array.from(fileList || []);
        const rejected = incoming.filter((file) => !isImage(file));
        if (rejected.length) this.error = options.messages.notImage;
        for (const file of incoming.filter(isImage)) {
          if (files.some((existing) => fileKey(existing) === fileKey(file))) continue;
          if (files.length >= options.max) {
            this.error = options.messages.tooMany;
            break;
          }
          files.push(file);
          this.items.push({ key: fileKey(file), name: file.name, url: canPreview(file) ? URL.createObjectURL(file) : null });
        }
        this.sync();
      },

      remove(index) {
        const [item] = this.items.splice(index, 1);
        if (item && item.url) URL.revokeObjectURL(item.url);
        files.splice(index, 1);
        this.error = "";
        this.sync();
      },

      onDrop(event) {
        this.dragging = false;
        this.add(event.dataTransfer.files);
      },

      onLeave(event) {
        // dragleave odpala też przy wejściu na element potomny
        if (!event.currentTarget.contains(event.relatedTarget)) this.dragging = false;
      },

      sync() {
        const transfer = new DataTransfer();
        files.forEach((file) => transfer.items.add(file));
        this.$refs.input.files = transfer.files;
      },
    };
  });
});
