document.addEventListener("DOMContentLoaded", () => {
  const settingsForm = document.getElementById("device-settings-form");
  if (!settingsForm) return; // Bukan halaman Pengaturan Perangkat

  const nameInput = document.getElementById("device-name-input");
  const idInput = document.getElementById("device-id-input");
  const streamInput = document.getElementById("device-stream-input");
  const saveBtn = document.getElementById("btn-save-device-settings");

  settingsForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    if (saveBtn) saveBtn.disabled = true;

    try {
      const res = await window.Smartbell.apiFetch("/api/device/settings", {
        method: "PUT",
        body: JSON.stringify({
          name: nameInput ? nameInput.value : "",
          device_id: idInput ? idInput.value : "",
          stream_url: streamInput ? streamInput.value : "",
        }),
      });
      window.Smartbell.showToast(res.message || "Pengaturan perangkat disimpan.", "success");
    } catch (err) {
      window.Smartbell.showToast(err.message, "error");
    } finally {
      if (saveBtn) saveBtn.disabled = false;
    }
  });

  setInterval(async () => {
    try {
      const data = await window.Smartbell.apiFetch("/api/device/status");
      if (data.device) {
        window.Smartbell.updateHeaderDeviceStatus(data.device);
        const statusText = document.getElementById("settings-device-status");
        const hbText = document.getElementById("settings-last-heartbeat");
        if (statusText) {
          statusText.textContent = data.device.is_online ? "Online" : "Offline";
          statusText.className = `status-pill ${data.device.is_online ? "online" : "offline"}`;
        }
        if (hbText) {
          hbText.textContent = data.device.last_heartbeat_wib;
        }
      }
    } catch (_) {}
  }, 3000);
});
