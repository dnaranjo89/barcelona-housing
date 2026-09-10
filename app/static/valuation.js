(() => {
  "use strict";

  const root = document.getElementById("valuation");
  if (!root) return;
  const form = document.getElementById("valuation-form");
  const editors = document.getElementById("valuation-editors");
  const saveButton = document.getElementById("valuation-save");
  const status = document.getElementById("valuation-status");
  const error = document.getElementById("valuation-error");
  const summary = document.getElementById("valuation-summary");
  const cards = new Map();
  const changes = new Map();
  let saved;
  let current;
  let timer;
  let controller;
  let sequence = 0;
  let saving = false;
  const endpoint = `/api/listings/${encodeURIComponent(root.dataset.listingId)}/valuation`;
  const number = (value, decimals = 3) => new Intl.NumberFormat("es-ES", {
    maximumFractionDigits: decimals,
  }).format(value);
  const showError = (message) => {
    error.textContent = message;
    error.hidden = !message;
  };
  const factorFor = (valuation, key) => valuation.factors.find((factor) => factor.key === key);
  const equivalent = (left, right) => {
    if (left === null || right === null) return left === right;
    return left.coefficient === right.coefficient &&
      left.criterion === right.criterion && left.reason === right.reason;
  };
  const pendingOverride = (key) => changes.has(key)
    ? changes.get(key) : factorFor(saved, key).override;
  const valid = () => [...cards.values()].every(({ coefficient, reason }) =>
    coefficient.validity.valid && reason.validity.valid);
  const cancelPreview = () => {
    clearTimeout(timer);
    sequence += 1;
    if (controller) controller.abort();
    controller = null;
    summary.setAttribute("aria-busy", "false");
  };

  function renderMode(key) {
    const card = cards.get(key);
    const override = pendingOverride(key);
    card.element.querySelector('[data-field="mode"]').textContent = changes.has(key)
      ? (override === null ? "Restaurar IA · sin guardar" : "Ajuste manual · sin guardar")
      : (override === null ? "Propuesta de IA" : "Ajuste manual guardado");
    card.element.classList.toggle("valuation-factor-manual", override !== null);
  }

  function syncEditor(factor) {
    const card = cards.get(factor.key);
    card.criterion.value = factor.override
      ? (factor.override.criterion ?? "") : factor.observation.criterion;
    card.coefficient.value = factor.applied_coefficient;
    card.reason.value = factor.override ? factor.override.reason : "";
  }

  function render(valuation, syncAll = false) {
    current = valuation;
    root.querySelectorAll("[data-metric]").forEach((element) => {
      const value = valuation[element.dataset.metric];
      element.textContent = value === null ? "—"
        : number(value, Number(element.dataset.decimals)) + element.dataset.unit;
    });
    root.querySelectorAll("[data-summary]").forEach((element) => {
      element.textContent = valuation[element.dataset.summary] || "—";
    });
    const warnings = document.getElementById("valuation-warnings");
    warnings.replaceChildren(...valuation.warnings.map((warning) => {
      const li = document.createElement("li");
      li.textContent = warning;
      return li;
    }));
    valuation.factors.forEach((factor) => {
      const card = cards.get(factor.key);
      const criterion = card.rule.criteria.find((choice) => choice.id === factor.observation.criterion);
      const fields = {
        criterion: criterion ? criterion.label : "Sin información",
        evidence: factor.observation.evidence || "Sin evidencia disponible.",
        source: factor.observation.source,
        confidence: `${number(factor.observation.confidence * 100, 0)} %`,
        proposed: `${number(factor.proposed_coefficient)}×`,
        applied: `${number(factor.applied_coefficient)}×`,
        note: factor.note || "",
      };
      Object.entries(fields).forEach(([key, value]) => {
        card.element.querySelector(`[data-field="${key}"]`).textContent = value;
      });
      card.element.querySelector('[data-field="note"]').hidden = !factor.note;
      if (syncAll || factor.override === null) syncEditor(factor);
      renderMode(factor.key);
    });
    summary.classList.remove("valuation-stale");
  }

  function payload() {
    return { changes: [...changes].map(([key, override]) => ({ key, override })) };
  }

  async function request(method, body, signal) {
    const response = await fetch(endpoint + (method === "POST" ? "/preview" : ""), {
      method,
      headers: { "Content-Type": "application/json", Accept: "application/json" },
      credentials: "same-origin",
      body: JSON.stringify(body),
      signal,
    });
    let data;
    try {
      data = await response.json();
    } catch {
      throw new Error(`El servidor no devolvió una respuesta válida (HTTP ${response.status}).`);
    }
    if (!response.ok) {
      let detail = typeof data.detail === "string" ? data.detail : "";
      if (Array.isArray(data.detail)) {
        detail = data.detail.map((entry) => typeof entry.msg === "string" ? entry.msg : "")
          .filter(Boolean).join("; ");
      }
      throw new Error(detail || `El servidor rechazó la solicitud (HTTP ${response.status}).`);
    }
    if (!data || !Array.isArray(data.factors) || !Array.isArray(data.warnings) ||
        data.factors.length !== cards.size ||
        [...cards.keys()].some((key) => !data.factors.some((factor) =>
          factor.key === key && factor.observation &&
          Number.isFinite(factor.applied_coefficient)))) {
      throw new Error("La respuesta de valoración está incompleta.");
    }
    return data;
  }

  async function preview(version) {
    const activeController = new AbortController();
    controller = activeController;
    summary.setAttribute("aria-busy", "true");
    status.textContent = "Cambios sin guardar · recalculando vista previa…";
    try {
      const result = await request("POST", payload(), activeController.signal);
      if (version !== sequence || saving) return;
      render(result);
      status.textContent = "Vista previa actualizada · cambios sin guardar.";
    } catch (failure) {
      if (version !== sequence || saving) return;
      showError(`No se pudo recalcular la vista previa. ${failure.message} Revisa los datos o vuelve a intentarlo con Guardar cambios.`);
      status.textContent = "Cambios sin guardar · la vista previa no está actualizada.";
    } finally {
      if (version === sequence) {
        summary.setAttribute("aria-busy", "false");
        controller = null;
      }
    }
  }

  function changed() {
    cancelPreview();
    showError("");
    cards.forEach((card, key) => renderMode(key));
    const hasChanges = changes.size > 0;
    saveButton.disabled = !hasChanges || !valid();
    if (!hasChanges) {
      render(saved, true);
      status.textContent = "Valoración actual · sin cambios pendientes.";
      return;
    }
    summary.classList.add("valuation-stale");
    if (!valid()) {
      status.textContent = "Cambios sin guardar · vista previa no actualizada.";
      showError("Introduce un coeficiente numérico dentro del intervalo indicado en cada factor.");
      return;
    }
    status.textContent = "Cambios sin guardar · vista previa pendiente de recalcular.";
    const version = sequence;
    timer = setTimeout(() => preview(version), 350);
  }

  function setChange(key, override) {
    if (equivalent(override, factorFor(saved, key).override)) changes.delete(key);
    else changes.set(key, override);
  }

  function edit(key, input) {
    if (saving) return;
    const card = cards.get(key);
    if (input === "criterion" && card.criterion.value) {
      const choice = card.rule.criteria.find((criterion) => criterion.id === card.criterion.value);
      card.coefficient.value = choice.coefficient;
    }
    if (input === "coefficient") card.criterion.value = "";
    setChange(key, {
      coefficient: card.coefficient.valueAsNumber,
      criterion: card.criterion.value || null,
      reason: card.reason.value,
    });
    card.element.querySelector('[data-field="applied"]').textContent = card.coefficient.validity.valid
      ? `${number(card.coefficient.valueAsNumber)}× (sin guardar)` : "— (valor no válido)";
    changed();
  }

  function reset(key) {
    setChange(key, null);
    const factor = factorFor(current, key);
    syncEditor({ ...factor, override: null, applied_coefficient: factor.proposed_coefficient });
  }

  try {
    saved = JSON.parse(root.dataset.valuation);
    current = saved;
    root.querySelectorAll("[data-factor]").forEach((element) => {
      const key = element.dataset.factor;
      const card = {
        element,
        rule: JSON.parse(element.dataset.rule),
        criterion: element.querySelector('[data-input="criterion"]'),
        coefficient: element.querySelector('[data-input="coefficient"]'),
        reason: element.querySelector('[data-input="reason"]'),
      };
      cards.set(key, card);
      card.criterion.addEventListener("change", () => edit(key, "criterion"));
      card.coefficient.addEventListener("input", () => edit(key, "coefficient"));
      card.reason.addEventListener("input", () => edit(key, "reason"));
      element.querySelector("[data-reset]").addEventListener("click", () => {
        if (saving) return;
        reset(key);
        changed();
      });
    });
    render(saved, true);
    editors.disabled = false;
  } catch {
    showError("No se pudo iniciar el editor de valoración. Recarga la página para volver a intentarlo.");
    return;
  }

  document.getElementById("valuation-reset-all").addEventListener("click", () => {
    if (saving) return;
    cards.forEach((card, key) => reset(key));
    changed();
  });

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (saving || !changes.size || !form.reportValidity()) return;
    cancelPreview();
    saving = true;
    editors.disabled = true;
    showError("");
    status.textContent = "Guardando cambios… No cierres esta página.";
    try {
      const result = await request("PATCH", payload());
      saved = result;
      changes.clear();
      render(result, true);
      status.textContent = "Cambios guardados. Valoración actualizada.";
    } catch (failure) {
      showError(`No se pudo confirmar el guardado. ${failure.message} Tus cambios siguen en el editor; vuelve a pulsar Guardar cambios.`);
      status.textContent = "Cambios sin guardar · guardado no confirmado.";
    } finally {
      saving = false;
      editors.disabled = false;
      saveButton.disabled = !changes.size || !valid();
    }
  });

  window.addEventListener("beforeunload", (event) => {
    if (!changes.size) return;
    event.preventDefault();
    event.returnValue = "";
  });
})();
