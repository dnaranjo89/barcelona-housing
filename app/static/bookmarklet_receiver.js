(() => {
  const status = document.getElementById("capture-status");
  const token = document.body.dataset.captureToken;
  let importing = false;

  function decodeFragment() {
    const encoded = new URLSearchParams(window.location.hash.slice(1)).get("capture");
    if (!encoded) return null;
    try {
      const padded = encoded.replace(/-/g, "+").replace(/_/g, "/")
        + "=".repeat((4 - encoded.length % 4) % 4);
      const binary = atob(padded);
      const bytes = Uint8Array.from(binary, (character) => character.charCodeAt(0));
      return new TextDecoder().decode(bytes);
    } catch {
      throw new Error("El contenido recibido no es válido");
    }
  }

  async function importPayload(payload) {
    if (importing || typeof payload !== "string") return;
    importing = true;
    status.textContent = "Analizando los anuncios con IA…";

    const body = new URLSearchParams({ token, payload });
    try {
      const response = await fetch("/bookmarklet/import", {
        method: "POST",
        headers: { "Content-Type": "application/x-www-form-urlencoded" },
        body,
      });
      const result = await response.json();
      if (!response.ok) {
        throw new Error(result.detail || "No se pudo importar la página");
      }
      status.textContent = `Importados ${result.imported} anuncios. Abriendo el ranking…`;
      window.location.replace(`/?message=Importados ${result.imported} anuncios desde Idealista`);
    } catch (error) {
      importing = false;
      status.textContent = `Error: ${error.message}`;
    }
  }

  window.addEventListener("message", (event) => {
    let hostname;
    try {
      hostname = new URL(event.origin).hostname;
    } catch {
      return;
    }
    if (hostname !== "idealista.com" && !hostname.endsWith(".idealista.com")) return;
    void importPayload(event.data);
  });

  try {
    const captured = decodeFragment();
    if (captured) {
      history.replaceState(null, "", window.location.pathname + window.location.search);
      void importPayload(captured);
    }
  } catch (error) {
    status.textContent = `Error: ${error.message}`;
  }

  window.setTimeout(() => {
    if (!importing) {
      status.textContent =
        "No se recibió contenido. Vuelve a Idealista y ejecuta otra vez el marcador.";
    }
  }, 10000);
})();
