/**
 * Client Live Camera terintegrasi dengan Streaming Relay Server (smartbell-live).
 * - Mengambil token sementara HMAC-SHA256 dari backend Flask (/api/live/token).
 * - Menampilkan MJPEG stream langsung dari relay server melalui elemen <img>.
 * - Memantau /health dan /status?token=... secara berkala (CORS-ready).
 * - Mendukung pembaruan token otomatis, auto-reconnect, dan status online/offline/connecting/reconnecting.
 */
class LiveRelayClient {
  constructor({ imgEl, onStatusChange, onFrameInfo }) {
    this.imgEl = imgEl;
    this.onStatusChange = onStatusChange || (() => {});
    this.onFrameInfo = onFrameInfo || (() => {});

    this.liveServerUrl = "";
    this.token = "";
    this.ttlSeconds = 120;
    this.state = "connecting";

    this.connectTimeoutId = null;
    this.reconnectTimerId = null;
    this.tokenRefreshTimerId = null;
    this.statusPollTimerId = null;
    this.isStopped = false;

    this.bindImgEvents();
  }

  bindImgEvents() {
    if (!this.imgEl) return;

    this.imgEl.addEventListener("load", () => {
      this.clearConnectTimeout();
      this.clearReconnectTimer();
      this.setState("online", "Live stream terhubung ke streaming relay server.");
    });

    this.imgEl.addEventListener("error", () => {
      this.clearConnectTimeout();
      if (this.isStopped) return;
      this.setState(
        "reconnecting",
        "Koneksi stream terputus. Mencoba menghubungkan ulang secara otomatis..."
      );
      this.scheduleReconnect();
    });
  }

  setState(state, message) {
    this.state = state;
    this.onStatusChange(state, message);
  }

  clearConnectTimeout() {
    if (this.connectTimeoutId) {
      clearTimeout(this.connectTimeoutId);
      this.connectTimeoutId = null;
    }
  }

  clearReconnectTimer() {
    if (this.reconnectTimerId) {
      clearTimeout(this.reconnectTimerId);
      this.reconnectTimerId = null;
    }
  }

  clearTokenRefreshTimer() {
    if (this.tokenRefreshTimerId) {
      clearTimeout(this.tokenRefreshTimerId);
      this.tokenRefreshTimerId = null;
    }
  }

  async fetchToken() {
    const data = await window.Smartbell.apiFetch("/api/live/token");
    this.liveServerUrl = (data.live_server_url || "").replace(/\/+$/, "");
    this.token = data.token || "";
    this.ttlSeconds = Number(data.ttl_seconds || 120);
    this.scheduleTokenRefresh();
    return data;
  }

  scheduleTokenRefresh() {
    this.clearTokenRefreshTimer();
    // Perbarui token sebelum masa berlaku habis (minimal setiap 15 detik, idealnya TTL - 20s)
    const refreshDelayMs = Math.max(15000, (this.ttlSeconds - 20) * 1000);
    this.tokenRefreshTimerId = setTimeout(async () => {
      if (this.isStopped) return;
      try {
        await this.fetchToken();
        if (this.imgEl && this.state === "online") {
          this.applyStreamSrc();
        }
      } catch (_) {
        // Jika gagal memperbarui token, biarkan siklus reconnect menangani
      }
    }, refreshDelayMs);
  }

  applyStreamSrc() {
    if (!this.imgEl || !this.liveServerUrl || !this.token) return;
    const streamUrl = `${this.liveServerUrl}/stream?token=${encodeURIComponent(this.token)}`;
    this.imgEl.removeAttribute("src");
    setTimeout(() => {
      if (!this.isStopped && this.imgEl) {
        this.imgEl.src = streamUrl;
      }
    }, 80);
  }

  scheduleReconnect(delayMs = 4000) {
    if (this.isStopped || this.reconnectTimerId) return;
    this.reconnectTimerId = setTimeout(() => {
      this.reconnectTimerId = null;
      if (!this.isStopped) {
        this.connect(true);
      }
    }, delayMs);
  }

  async checkRelayHealthAndStatus() {
    if (!this.liveServerUrl) return;

    try {
      const healthRes = await fetch(`${this.liveServerUrl}/health`, {
        method: "GET",
        mode: "cors",
        cache: "no-store",
      });

      if (!healthRes.ok) {
        this.onFrameInfo(null, false);
        if (this.state !== "reconnecting") {
          this.setState("offline", "Streaming relay server sedang tidak sehat.");
        }
        return;
      }
    } catch (_) {
      this.onFrameInfo(null, false);
      if (this.state === "connecting" || this.state === "online") {
        this.setState(
          "offline",
          "Streaming relay server belum tersedia. Pastikan service smartbell-live berjalan."
        );
      }
      return;
    }

    if (!this.token) return;

    try {
      const statusRes = await fetch(
        `${this.liveServerUrl}/status?token=${encodeURIComponent(this.token)}`,
        {
          method: "GET",
          mode: "cors",
          cache: "no-store",
        }
      );

      if (statusRes.status === 401 || statusRes.status === 403) {
        await this.fetchToken();
        return;
      }

      if (statusRes.ok) {
        const statusData = await statusRes.json().catch(() => ({}));
        this.onFrameInfo(statusData, true);
        if (statusData.camera_online === false && this.state !== "reconnecting") {
          this.setState("offline", "ESP32-CAM belum terhubung ke streaming relay server.");
        }
      }
    } catch (_) {
      this.onFrameInfo(null, false);
    }
  }

  async connect(isReconnect = false) {
    this.isStopped = false;
    this.clearConnectTimeout();
    this.clearReconnectTimer();

    this.setState(
      isReconnect ? "reconnecting" : "connecting",
      isReconnect
        ? "Menghubungkan ulang ke streaming relay server..."
        : "Menghubungkan ke streaming relay server..."
    );

    try {
      await this.fetchToken();
    } catch (err) {
      this.setState("offline", err.message || "Gagal mengambil token streaming.");
      this.scheduleReconnect(5000);
      return;
    }

    if (!this.liveServerUrl) {
      this.setState("offline", "Alamat LIVE_SERVER_URL belum dikonfigurasi.");
      return;
    }

    this.applyStreamSrc();

    this.connectTimeoutId = setTimeout(() => {
      if (this.imgEl && (!this.imgEl.complete || this.imgEl.naturalWidth === 0)) {
        this.setState(
          "reconnecting",
          "Streaming belum merespons. Mencoba menghubungkan ulang..."
        );
        this.scheduleReconnect(4000);
      }
    }, 8000);

    if (!this.statusPollTimerId) {
      this.checkRelayHealthAndStatus();
      this.statusPollTimerId = setInterval(() => {
        if (!this.isStopped) {
          this.checkRelayHealthAndStatus();
        }
      }, 3000);
    }
  }

  reconnect() {
    this.connect(true);
  }

  stop() {
    this.isStopped = true;
    this.clearConnectTimeout();
    this.clearReconnectTimer();
    this.clearTokenRefreshTimer();
    if (this.statusPollTimerId) {
      clearInterval(this.statusPollTimerId);
      this.statusPollTimerId = null;
    }
    if (this.imgEl) {
      this.imgEl.removeAttribute("src");
    }
    this.setState("offline", "Stream dihentikan.");
  }
}

window.LiveRelayClient = LiveRelayClient;

document.addEventListener("DOMContentLoaded", () => {
  const streamImg = document.getElementById("live-stream-img");
  if (!streamImg) return; // Bukan halaman Live Camera

  const overlay = document.getElementById("live-stream-overlay");
  const overlayMsg = document.getElementById("live-stream-overlay-msg");
  const statusBadge = document.getElementById("camera-status-badge");
  const statusText = document.getElementById("camera-status-text");
  const frameInfoEl = document.getElementById("live-frame-info");
  const reconnectBtn = document.getElementById("btn-reconnect-stream");
  const fullscreenBtn = document.getElementById("btn-fullscreen-stream");
  const streamContainer = document.getElementById("live-stream-container");

  function setStatus(state, message) {
    if (statusBadge && statusText) {
      statusBadge.classList.remove("online", "offline");
      if (state === "online") {
        statusBadge.classList.add("online");
        statusText.textContent = "Online";
      } else if (state === "connecting") {
        statusText.textContent = "Connecting...";
      } else if (state === "reconnecting") {
        statusText.textContent = "Reconnecting...";
      } else {
        statusBadge.classList.add("offline");
        statusText.textContent = "Offline";
      }
    }

    if (overlay && overlayMsg) {
      if (state === "online") {
        overlay.style.display = "none";
      } else {
        overlay.style.display = "flex";
        overlayMsg.textContent = message;
      }
    }
  }

  function updateFrameInfo(statusData, relayHealthy) {
    if (!frameInfoEl) return;
    if (!relayHealthy || !statusData) {
      frameInfoEl.textContent = "Relay server: belum terjangkau";
      return;
    }
    const parts = ["Relay server: aktif"];
    if (typeof statusData.fps !== "undefined") {
      parts.push(`FPS: ${statusData.fps}`);
    }
    if (typeof statusData.frames_received !== "undefined") {
      parts.push(`Frame: ${statusData.frames_received}`);
    } else if (typeof statusData.frame_count !== "undefined") {
      parts.push(`Frame: ${statusData.frame_count}`);
    }
    frameInfoEl.textContent = parts.join(" • ");
  }

  const client = new LiveRelayClient({
    imgEl: streamImg,
    onStatusChange: setStatus,
    onFrameInfo: updateFrameInfo,
  });

  client.connect(false);

  if (reconnectBtn) {
    reconnectBtn.addEventListener("click", () => {
      client.reconnect();
      window.Smartbell.showToast("Menghubungkan ulang ke streaming relay server...", "info");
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

  // Polling status perangkat ESP32-CAM (heartbeat) di header setiap 3 detik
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
