document.addEventListener("DOMContentLoaded", () => {
  const gallery = document.getElementById("history-gallery");
  if (!gallery) return; // Bukan halaman Riwayat Pengunjung

  const previewModal = document.getElementById("preview-modal");
  const previewImg = document.getElementById("preview-modal-img");
  const previewCaption = document.getElementById("preview-modal-caption");
  const previewDownload = document.getElementById("preview-modal-download");
  const closePreviewBtn = document.getElementById("btn-close-preview");

  const deleteModal = document.getElementById("delete-modal");
  const deleteFilename = document.getElementById("delete-modal-filename");
  const confirmDeleteBtn = document.getElementById("btn-confirm-delete");
  const cancelDeleteBtn = document.getElementById("btn-cancel-delete");

  let pendingDeleteId = null;
  let pendingDeleteCard = null;

  function openPreview(imageUrl, downloadUrl, caption) {
    if (!previewModal || !previewImg) return;
    previewImg.src = imageUrl;
    if (previewCaption) previewCaption.textContent = caption;
    if (previewDownload) previewDownload.href = downloadUrl;
    previewModal.classList.add("open");
  }

  function closePreview() {
    if (previewModal) previewModal.classList.remove("open");
    if (previewImg) previewImg.removeAttribute("src");
  }

  function openDeleteConfirm(photoId, label, cardEl) {
    pendingDeleteId = photoId;
    pendingDeleteCard = cardEl;
    if (deleteFilename) deleteFilename.textContent = label;
    if (deleteModal) deleteModal.classList.add("open");
  }

  function closeDeleteConfirm() {
    pendingDeleteId = null;
    pendingDeleteCard = null;
    if (deleteModal) deleteModal.classList.remove("open");
  }

  gallery.addEventListener("click", (e) => {
    const previewTrigger = e.target.closest("[data-action='preview']");
    if (previewTrigger) {
      openPreview(
        previewTrigger.dataset.imageUrl,
        previewTrigger.dataset.downloadUrl,
        previewTrigger.dataset.caption
      );
      return;
    }

    const deleteTrigger = e.target.closest("[data-action='delete']");
    if (deleteTrigger) {
      const card = deleteTrigger.closest(".photo-card");
      openDeleteConfirm(
        deleteTrigger.dataset.photoId,
        deleteTrigger.dataset.label,
        card
      );
    }
  });

  if (closePreviewBtn) closePreviewBtn.addEventListener("click", closePreview);
  if (previewModal) {
    previewModal.addEventListener("click", (e) => {
      if (e.target === previewModal) closePreview();
    });
  }

  if (cancelDeleteBtn) cancelDeleteBtn.addEventListener("click", closeDeleteConfirm);
  if (deleteModal) {
    deleteModal.addEventListener("click", (e) => {
      if (e.target === deleteModal) closeDeleteConfirm();
    });
  }

  if (confirmDeleteBtn) {
    confirmDeleteBtn.addEventListener("click", async () => {
      if (!pendingDeleteId) return;
      confirmDeleteBtn.disabled = true;
      try {
        await window.Smartbell.apiFetch(`/api/photos/${pendingDeleteId}`, {
          method: "DELETE",
        });
        if (pendingDeleteCard) {
          pendingDeleteCard.remove();
        }
        closeDeleteConfirm();
        window.Smartbell.showToast("Foto berhasil dihapus.", "success");
        if (gallery.querySelectorAll(".photo-card").length === 0) {
          window.location.reload();
        }
      } catch (err) {
        window.Smartbell.showToast(err.message, "error");
      } finally {
        confirmDeleteBtn.disabled = false;
      }
    });
  }

  // Polling status perangkat di header setiap 3 detik
  setInterval(async () => {
    try {
      const data = await window.Smartbell.apiFetch("/api/device/status");
      if (data.device) window.Smartbell.updateHeaderDeviceStatus(data.device);
    } catch (_) {}
  }, 3000);
});
