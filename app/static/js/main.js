(function () {
  const THEME_KEY = "smartbell_theme";

  function applyTheme(theme) {
    document.documentElement.setAttribute("data-theme", theme);
    localStorage.setItem(THEME_KEY, theme);
    const icon = document.getElementById("theme-toggle-icon");
    if (icon) {
      icon.setAttribute("data-lucide", theme === "dark" ? "sun" : "moon");
      if (window.lucide) {
        window.lucide.createIcons();
      }
    }
    window.dispatchEvent(new CustomEvent("smartbell:themechange", { detail: { theme } }));
  }

  function initTheme() {
    const saved = localStorage.getItem(THEME_KEY) || "light";
    applyTheme(saved);
    const btn = document.getElementById("theme-toggle-btn");
    if (btn) {
      btn.addEventListener("click", () => {
        const current = document.documentElement.getAttribute("data-theme") || "light";
        applyTheme(current === "dark" ? "light" : "dark");
      });
    }
  }

  function initSidebar() {
    const sidebar = document.getElementById("sidebar");
    const backdrop = document.getElementById("sidebar-backdrop");
    const toggleBtn = document.getElementById("mobile-menu-btn");

    if (!sidebar || !backdrop || !toggleBtn) return;

    function closeSidebar() {
      sidebar.classList.remove("open");
      backdrop.classList.remove("open");
    }

    toggleBtn.addEventListener("click", () => {
      sidebar.classList.toggle("open");
      backdrop.classList.toggle("open");
    });

    backdrop.addEventListener("click", closeSidebar);
  }

  function getCsrfToken() {
    const meta = document.querySelector('meta[name="csrf-token"]');
    return meta ? meta.getAttribute("content") : "";
  }

  async function apiFetch(url, options = {}) {
    const headers = Object.assign({}, options.headers || {});
    const method = (options.method || "GET").toUpperCase();
    if (["POST", "PUT", "PATCH", "DELETE"].includes(method)) {
      headers["X-CSRF-Token"] = getCsrfToken();
      if (options.body && !(options.body instanceof FormData) && !headers["Content-Type"]) {
        headers["Content-Type"] = "application/json";
      }
    }

    const response = await fetch(url, {
      ...options,
      headers,
      credentials: "same-origin",
    });

    if (response.status === 401) {
      window.location.href = "/login";
      throw new Error("Sesi berakhir. Silakan login kembali.");
    }

    const data = await response.json().catch(() => ({}));
    if (!response.ok) {
      throw new Error(data.error || `Permintaan gagal (${response.status})`);
    }
    return data;
  }

  function showToast(message, type = "info") {
    const container = document.getElementById("toast-container");
    if (!container) return;

    const toast = document.createElement("div");
    toast.className = `toast ${type}`;
    toast.textContent = message;
    container.appendChild(toast);

    setTimeout(() => {
      toast.remove();
    }, 3500);
  }

  function updateHeaderDeviceStatus(device) {
    const pill = document.getElementById("header-device-status");
    const text = document.getElementById("header-device-status-text");
    if (!pill || !text || !device) return;

    pill.classList.remove("online", "offline");
    pill.classList.add(device.is_online ? "online" : "offline");
    text.textContent = device.is_online ? "ESP32-CAM Online" : "ESP32-CAM Offline";
  }

  window.Smartbell = {
    apiFetch,
    showToast,
    getCsrfToken,
    updateHeaderDeviceStatus,
  };

  document.addEventListener("DOMContentLoaded", () => {
    initTheme();
    initSidebar();
    if (window.lucide) {
      window.lucide.createIcons();
    }
  });
})();
