/**
 * Adapter terisolasi untuk pengelolaan Live Streaming Kamera ESP32-CAM.
 * Tahap awal menggunakan MJPEG langsung di jaringan lokal.
 * Dapat diperluas di masa depan untuk akses jarak jauh (mis. WebSocket/Relay/WebRTC)
 * tanpa mengubah logika UI utama.
 */
class LiveStreamAdapter {
  constructor({ imgEl, onStatusChange }) {
    this.imgEl = imgEl;
    this.onStatusChange = onStatusChange || (() => {});
    this.currentUrl = "";
    this.connectTimeoutId = null;
    this.bindEvents();
  }

  bindEvents() {
    if (!this.imgEl) return;

    this.imgEl.addEventListener("load", () => {
      this.clearConnectTimeout();
      this.onStatusChange("connected", "Terhubung ke stream kamera MJPEG.");
    });

    this.imgEl.addEventListener("error", () => {
      this.clearConnectTimeout();
      this.onStatusChange(
        "disconnected",
        "Kamera tidak terhubung. Pastikan ESP32-CAM aktif dan berada pada jaringan yang sama."
      );
    });
  }

  clearConnectTimeout() {
    if (this.connectTimeoutId) {
      clearTimeout(this.connectTimeoutId);
      this.connectTimeoutId = null;
    }
  }

  connect(streamUrl) {
    if (!this.imgEl || !streamUrl) {
      this.onStatusChange("disconnected", "URL kamera belum dikonfigurasi.");
      return;
    }

    this.currentUrl = streamUrl.trim();
    this.clearConnectTimeout();
    this.onStatusChange("connecting", "Menghubungkan ke stream ESP32-CAM...");

    // Kosongkan src sebentar lalu set URL asli tanpa query string tambahan
    // agar kompatibel dengan firmware ESP32-CAM yang mencocokkan path "/stream" secara persis
    this.imgEl.removeAttribute("src");
    setTimeout(() => {
      this.imgEl.src = this.currentUrl;
    }, 100);

    this.connectTimeoutId = setTimeout(() => {
      if (!this.imgEl.complete || this.imgEl.naturalWidth === 0) {
        this.onStatusChange(
          "disconnected",
          "Waktu koneksi habis. Periksa alamat IP/port stream ESP32-CAM."
        );
      }
    }, 8000);
  }

  reconnect() {
    this.connect(this.currentUrl);
  }

  disconnect() {
    this.clearConnectTimeout();
    if (this.imgEl) {
      this.imgEl.removeAttribute("src");
    }
    this.onStatusChange("disconnected", "Stream dihentikan.");
  }
}

window.LiveStreamAdapter = LiveStreamAdapter;

document.addEventListener("DOMContentLoaded", () => {
  const streamImg = document.getElementById("live-stream-img");
  if (!streamImg) return; // Bukan halaman Live Camera

  const overlay = document.getElementById("live-stream-overlay");
  const overlayMsg = document.getElementById("live-stream-overlay-msg");
  const statusBadge = document.getElementById("camera-status-badge");
  const statusText = document.getElementById("camera-status-text");
  const urlInput = document.getElementById("live-url-input");
  const reconnectBtn = document.getElementById("btn-reconnect-stream");
  const fullscreenBtn = document.getElementById("btn-fullscreen-stream");
  const saveUrlBtn = document.getElementById("btn-save-stream-url");
  const streamContainer = document.getElementById("live-stream-container");

  function setStatus(state, message) {
    if (statusBadge && statusText) {
      statusBadge.classList.remove("online", "offline");
      if (state === "connected") {
        statusBadge.classList.add("online");
        statusText.textContent = "Kamera Terhubung";
      } else if (state === "connecting") {
        statusText.textContent = "Menghubungkan...";
      } else {
        statusBadge.classList.add("offline");
        statusText.textContent = "Kamera Tidak Terhubung";
      }
    }

    if (overlay && overlayMsg) {
      if (state === "connected") {
        overlay.style.display = "none";
      } else {
        overlay.style.display = "flex";
        overlayMsg.textContent = message;
      }
    }
  }

  const adapter = new LiveStreamAdapter({
    imgEl: streamImg,
    onStatusChange: setStatus,
  });

  if (urlInput && urlInput.value) {
    adapter.connect(urlInput.value);
  }

  if (reconnectBtn) {
    reconnectBtn.addEventListener("click", () => {
      const url = urlInput ? urlInput.value.trim() : "";
      adapter.connect(url);
      window.Smartbell.showToast("Menghubungkan ulang ke kamera...", "info");
    });
  }

  if (fullscreenBtn && streamContainer) {
    fullscreenBtn.addEventListener("click", () => {
      if (!document.fullscreenElement) {
        streamContainer.requestFullscreen().catch(() => {
          window.Smartbell.showToast("Mode fullscreen tidak didukung browser ini.", "error");
        });
      } else {
        document.exitFullscreen();
      }
    });
  }

  if (saveUrlBtn && urlInput) {
    saveUrlBtn.addEventListener("click", async () => {
      const newUrl = urlInput.value.trim();
      const deviceName = saveUrlBtn.dataset.deviceName || "Smartbell";
      const deviceId = saveUrlBtn.dataset.deviceId || "smartbell-001";
      saveUrlBtn.disabled = true;
      try {
        await window.Smartbell.apiFetch("/api/device/settings", {
          method: "PUT",
          body: JSON.stringify({
            name: deviceName,
            device_id: deviceId,
            stream_url: newUrl,
          }),
        });
        adapter.connect(newUrl);
        window.Smartbell.showToast("URL kamera berhasil disimpan dan diterapkan.", "success");
      } catch (err) {
        window.Smartbell.showToast(err.message, "error");
      } finally {
        saveUrlBtn.disabled = false;
      }
    });
  }

  // Polling status perangkat setiap 3 detik
  setInterval(async () => {
    try {
      const data = await window.Smartbell.apiFetch("/api/device/status");
      if (data.device) {
        window.Smartbell.updateHeaderDeviceStatus(data.device);
      }
    } catch (_) {
      // Abaikan error polling sementara
    }
  }, 3000);
});
