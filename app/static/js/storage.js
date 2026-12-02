document.addEventListener("DOMContentLoaded", () => {
  const autoDeleteForm = document.getElementById("auto-delete-form");
  if (!autoDeleteForm) return; // Bukan halaman Storage Management

  const enabledToggle = document.getElementById("auto-delete-enabled");
  const retentionSelect = document.getElementById("retention-days-select");
  const saveBtn = document.getElementById("btn-save-auto-delete");
  const cleanupBtn = document.getElementById("btn-run-cleanup-now");

  autoDeleteForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    if (saveBtn) saveBtn.disabled = true;

    try {
      const res = await window.Smartbell.apiFetch("/api/storage/auto-delete", {
        method: "PUT",
        body: JSON.stringify({
          enabled: Boolean(enabledToggle && enabledToggle.checked),
          retention_days: Number(retentionSelect ? retentionSelect.value : 7),
        }),
      });
      window.Smartbell.showToast(res.message || "Pengaturan auto-delete disimpan.", "success");
    } catch (err) {
      window.Smartbell.showToast(err.message, "error");
    } finally {
      if (saveBtn) saveBtn.disabled = false;
    }
  });

  if (cleanupBtn) {
    cleanupBtn.addEventListener("click", async () => {
      cleanupBtn.disabled = true;
      try {
        const res = await window.Smartbell.apiFetch("/api/storage/cleanup", {
          method: "POST",
        });
        window.Smartbell.showToast(res.message || "Pembersihan selesai.", "success");
        setTimeout(() => window.location.reload(), 700);
      } catch (err) {
        window.Smartbell.showToast(err.message, "error");
        cleanupBtn.disabled = false;
      }
    });
  }

  setInterval(async () => {
    try {
      const data = await window.Smartbell.apiFetch("/api/device/status");
      if (data.device) window.Smartbell.updateHeaderDeviceStatus(data.device);
    } catch (_) {}
  }, 3000);
});
