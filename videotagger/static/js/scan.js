// Scan starten, Fortschritt abfragen, abbrechen
"use strict";

const Scan = {
  timer: null,
  onDone: null,

  describe(s) {
    const parts = [
      t("scan.found", { count: s.found }),
      t("scan.new", { count: s.new }),
      t("scan.changed", { count: s.changed }),
      t("scan.moved", { count: s.moved }),
      t("scan.missing", { count: s.missing }),
    ];
    if (s.errors) parts.push(t("scan.errors", { count: s.errors }));
    let text = parts.join(" · ");
    if (s.skipped_folders && s.skipped_folders.length) {
      text += ` · ${t("scan.skipped_folders", { folders: s.skipped_folders.join(", ") })}`;
    }
    return text;
  },

  render(s) {
    const info = $("#scan-info"), bar = $("#scan-bar");
    const running = s.running;
    $("#scan-start").disabled = running;
    $("#scan-cancel").classList.toggle("hidden", !running);
    bar.classList.toggle("hidden", !running);
    if (running) {
      info.textContent = t("scan.running", { phase: t(`scan.phase_${s.phase}`), summary: this.describe(s) }) + (s.current ? `\n${s.current}` : "");
      info.style.whiteSpace = "pre-line";
    } else if (s.state === "done") {
      info.textContent = t("scan.done", { summary: this.describe(s) });
    } else if (s.state === "cancelled") {
      info.textContent = t("scan.cancelled", { summary: this.describe(s) });
    } else if (s.state === "failed") {
      info.textContent = t("scan.failed", { message: s.message });
    }
  },

  async poll() {
    clearTimeout(this.timer);
    try {
      const s = await api("GET", "/api/scan");
      this.render(s);
      if (s.running) {
        this.timer = setTimeout(() => this.poll(), 700);
      } else if (this.wasRunning && this.onDone) {
        this.onDone(s);
      }
      this.wasRunning = s.running;
    } catch (e) { showError(e); }
  },

  async start() {
    try {
      await api("POST", "/api/scan");
      this.wasRunning = true;
      this.poll();
    } catch (e) { showError(e); }
  },

  async cancel() {
    try { await api("POST", "/api/scan/cancel"); } catch (e) { showError(e); }
  },

  init(onDone) {
    this.onDone = onDone;
    $("#scan-start").addEventListener("click", () => this.start());
    $("#scan-cancel").addEventListener("click", () => this.cancel());
    this.poll();
  },
};
