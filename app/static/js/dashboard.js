document.addEventListener("DOMContentLoaded", () => {
  const chartCanvas = document.getElementById("visitors-chart");
  if (!chartCanvas) return; // Bukan halaman Dashboard

  let visitorChart = null;
  let lastKnownPhotoId = Number(chartCanvas.dataset.latestPhotoId || 0);

  function getChartColors() {
    const isDark = document.documentElement.getAttribute("data-theme") === "dark";
    return {
      grid: isDark ? "rgba(148, 163, 184, 0.14)" : "rgba(15, 23, 42, 0.08)",
      text: isDark ? "#cbd5e1" : "#475569",
      barBg: isDark ? "rgba(59, 130, 246, 0.78)" : "rgba(37, 99, 235, 0.85)",
      barBorder: isDark ? "#60a5fa" : "#1d4ed8",
    };
  }

  function renderOrUpdateChart(labels, values) {
    const colors = getChartColors();
    if (!visitorChart && window.Chart) {
      visitorChart = new window.Chart(chartCanvas, {
        type: "bar",
        data: {
          labels,
          datasets: [
            {
              label: "Jumlah Pengunjung",
              data: values,
              backgroundColor: colors.barBg,
              borderColor: colors.barBorder,
              borderWidth: 1,
              borderRadius: 6,
              maxBarThickness: 42,
            },
          ],
        },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          plugins: {
            legend: { display: false },
          },
          scales: {
            y: {
              beginAtZero: true,
              ticks: {
                precision: 0,
                color: colors.text,
              },
              grid: { color: colors.grid },
            },
            x: {
              ticks: { color: colors.text },
              grid: { display: false },
            },
          },
        },
      });
    } else if (visitorChart) {
      visitorChart.data.labels = labels;
      visitorChart.data.datasets[0].data = values;
      visitorChart.data.datasets[0].backgroundColor = colors.barBg;
      visitorChart.data.datasets[0].borderColor = colors.barBorder;
      visitorChart.options.scales.y.ticks.color = colors.text;
      visitorChart.options.scales.y.grid.color = colors.grid;
      visitorChart.options.scales.x.ticks.color = colors.text;
      visitorChart.update("none");
    }
  }

  const initialLabels = JSON.parse(chartCanvas.dataset.labels || "[]");
  const initialValues = JSON.parse(chartCanvas.dataset.values || "[]");
  renderOrUpdateChart(initialLabels, initialValues);

  window.addEventListener("smartbell:themechange", () => {
    if (visitorChart) {
      renderOrUpdateChart(visitorChart.data.labels, visitorChart.data.datasets[0].data);
    }
  });

  // Inisialisasi mini live camera di dashboard melalui LiveRelayClient
  const miniStreamImg = document.getElementById("dashboard-live-img");
  const miniOverlay = document.getElementById("dashboard-live-overlay");
  const miniOverlayMsg = document.getElementById("dashboard-live-overlay-msg");
  const miniStatusText = document.getElementById("dashboard-live-status");
  if (miniStreamImg && window.LiveRelayClient) {
    const miniClient = new window.LiveRelayClient({
      imgEl: miniStreamImg,
      onStatusChange: (state, msg) => {
        if (miniStatusText) {
          const labels = {
            online: "Online",
            offline: "Offline",
            connecting: "Connecting...",
            reconnecting: "Reconnecting...",
          };
          miniStatusText.textContent = labels[state] || "Offline";
        }
        if (!miniOverlay || !miniOverlayMsg) return;
        if (state === "online") {
          miniOverlay.style.display = "none";
        } else {
          miniOverlay.style.display = "flex";
          miniOverlayMsg.textContent = msg;
        }
      },
    });
    miniClient.connect(false);
    const miniReconnect = document.getElementById("btn-dashboard-reconnect");
    if (miniReconnect) {
      miniReconnect.addEventListener("click", () => miniClient.reconnect());
    }
  }

  function updateLatestPhotoSection(latest) {
    const container = document.getElementById("latest-photo-container");
    if (!container) return;

    if (!latest) {
      container.innerHTML = `
        <div class="empty-state">
          <i data-lucide="camera-off"></i>
          <div>Belum ada foto pengunjung yang masuk.</div>
        </div>`;
      if (window.lucide) window.lucide.createIcons();
      return;
    }

    const existingImg = document.getElementById("latest-visitor-img");
    if (!existingImg || Number(existingImg.dataset.photoId) !== latest.id) {
      container.innerHTML = `
        <div class="media-frame">
          <img id="latest-visitor-img" data-photo-id="${latest.id}" src="${latest.image_url}?_t=${Date.now()}" alt="Foto pengunjung terbaru">
        </div>
        <div class="media-meta">
          <span><strong>Waktu:</strong> ${latest.captured_at_wib}</span>
          <span><strong>Ukuran:</strong> ${latest.file_size_formatted}</span>
        </div>`;
    }
  }

  function updateRecentHistory(photos) {
    const grid = document.getElementById("recent-visitors-grid");
    if (!grid) return;

    if (!photos || photos.length === 0) {
      grid.innerHTML = `
        <div class="empty-state" style="grid-column: 1 / -1;">
          <i data-lucide="inbox"></i>
          <div>Belum ada riwayat pengunjung.</div>
        </div>`;
      if (window.lucide) window.lucide.createIcons();
      return;
    }

    grid.innerHTML = photos
      .map(
        (p) => `
      <div class="photo-card">
        <a href="/history" class="photo-thumb">
          <img src="${p.image_url}" alt="Pengunjung ${p.captured_at_wib}" loading="lazy">
        </a>
        <div class="photo-card-body">
          <div class="photo-meta-title">${p.captured_at_wib}</div>
          <div class="photo-meta-sub">${p.device_id} • ${p.file_size_formatted}</div>
        </div>
      </div>`
      )
      .join("");
  }

  async function pollDashboard() {
    try {
      const data = await window.Smartbell.apiFetch("/api/statistics");
      const totalEl = document.getElementById("stat-total-photos");
      const todayEl = document.getElementById("stat-today-visitors");
      const lastBellEl = document.getElementById("stat-last-bell");
      const deviceStatusEl = document.getElementById("stat-device-status");
      const deviceSubEl = document.getElementById("stat-device-sub");

      if (totalEl) totalEl.textContent = data.total_photos;
      if (todayEl) todayEl.textContent = data.today_visitors;
      if (lastBellEl) lastBellEl.textContent = data.last_bell_time_wib;

      if (data.device) {
        window.Smartbell.updateHeaderDeviceStatus(data.device);
        if (deviceStatusEl) {
          deviceStatusEl.textContent = data.device.is_online ? "Online" : "Offline";
        }
        if (deviceSubEl) {
          deviceSubEl.textContent = `Heartbeat: ${data.device.last_heartbeat_wib}`;
        }
      }

      if (data.latest_photo && data.latest_photo.id > lastKnownPhotoId) {
        if (lastKnownPhotoId !== 0) {
          window.Smartbell.showToast("Bel pintu ditekan! Foto pengunjung baru diterima.", "success");
        }
        lastKnownPhotoId = data.latest_photo.id;
      }

      updateLatestPhotoSection(data.latest_photo);
      updateRecentHistory(data.recent_photos);
      if (data.chart) {
        renderOrUpdateChart(data.chart.labels, data.chart.values);
      }
    } catch (_) {
      // Abaikan error polling sementara
    }
  }

  // Polling otomatis setiap 2.5 detik tanpa refresh halaman
  setInterval(pollDashboard, 2500);
});
