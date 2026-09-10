(() => {
  const button = document.getElementById("copy-bookmarklet");
  if (!button) return;
  button.addEventListener("click", async () => {
    try {
      await navigator.clipboard.writeText(button.dataset.bookmarklet);
      button.textContent = "Código copiado";
    } catch {
      button.textContent = "No se pudo copiar; mantén pulsado el enlace";
    }
  });
})();
