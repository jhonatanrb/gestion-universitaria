const state = {
  apiUrl: localStorage.getItem("gu_api_url") || "http://127.0.0.1:8000",
  token: localStorage.getItem("gu_token") || "",
  usuario: JSON.parse(localStorage.getItem("gu_usuario") || "null"),
};

const el = (id) => document.getElementById(id);

function setFeedback(targetId, msg, isError = false) {
  const node = el(targetId);
  if (!node) return;
  node.textContent = msg || "";
  node.classList.toggle("error", Boolean(isError));
}

function getRoles() {
  return new Set(state.usuario?.roles || []);
}

function applyRoleVisibility() {
  const roles = getRoles();
  const isAdmin = roles.has("ADMINISTRATIVO");
  const isStaff = isAdmin || roles.has("DOCENTE");

  document.querySelectorAll(".admin-only").forEach((node) => {
    node.classList.toggle("hidden", !isAdmin);
  });
  document.querySelectorAll(".staff-only").forEach((node) => {
    node.classList.toggle("hidden", !isStaff);
  });

  if (state.usuario?.id_usuario && roles.has("ESTUDIANTE") && !isAdmin) {
    if (el("insEstudianteId")) el("insEstudianteId").value = state.usuario.id_usuario;
  }
}

async function apiFetch(path, options = {}) {
  const headers = {
    "Content-Type": "application/json",
    ...(options.headers || {}),
  };
  if (state.token) {
    headers.Authorization = `Bearer ${state.token}`;
  }
  const res = await fetch(`${state.apiUrl}${path}`, { ...options, headers });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const detail = typeof data.detail === "string" ? data.detail : `Error HTTP ${res.status}`;
    throw new Error(detail);
  }
  return data;
}

function renderSession() {
  const loggedIn = Boolean(state.token && state.usuario);
  el("loginSection").classList.toggle("hidden", loggedIn);
  el("appSection").classList.toggle("hidden", !loggedIn);
  el("sessionBar").classList.toggle("hidden", !loggedIn);
  el("apiUrlInput").value = state.apiUrl;

  if (loggedIn) {
    const rolesTexto = (state.usuario.roles || []).join(", ") || "SIN ROL";
    el("userBadge").textContent = `${state.usuario.correo || "Usuario"} · [${rolesTexto}]`;
    applyRoleVisibility();
    cargarTodo();
  }
}

async function cargarMaterias() {
  const rows = await apiFetch("/materias");
  const isAdmin = getRoles().has("ADMINISTRATIVO");
  el("materiasBody").innerHTML = rows.map((m) => `
    <tr>
      <td>${m.id_materia}</td>
      <td>${m.codigo_materia}</td>
      <td>${m.nombre}</td>
      <td>${m.creditos}</td>
      <td>${isAdmin ? `<button class="btn btn-danger" onclick="eliminarMateria(${m.id_materia})">Eliminar</button>` : "-"}</td>
    </tr>
  `).join("") || `<tr><td colspan="5">Sin registros</td></tr>`;
}

async function cargarGrupos() {
  const rows = await apiFetch("/grupos");
  const isAdmin = getRoles().has("ADMINISTRATIVO");
  el("gruposBody").innerHTML = rows.map((g) => `
    <tr>
      <td>${g.id_grupo}</td>
      <td>${g.id_materia}</td>
      <td>${g.codigo_grupo}</td>
      <td>${g.id_docente}</td>
      <td>${g.cupo_maximo}</td>
      <td>${g.horario_texto}</td>
      <td>${isAdmin ? `<button class="btn btn-danger" onclick="eliminarGrupo(${g.id_grupo})">Eliminar</button>` : "-"}</td>
    </tr>
  `).join("") || `<tr><td colspan="7">Sin registros</td></tr>`;
}

async function cargarInscripciones() {
  const rows = await apiFetch("/inscripciones");
  el("inscripcionesBody").innerHTML = rows.map((i) => `
    <tr>
      <td>${i.id_inscripcion}</td>
      <td>${i.id_estudiante}</td>
      <td>${i.id_grupo}</td>
      <td>${i.estado}</td>
      <td>${i.nota_final ?? "-"}</td>
    </tr>
  `).join("") || `<tr><td colspan="5">Sin registros</td></tr>`;
}

async function cargarNotas() {
  const rows = await apiFetch("/notas");
  el("notasBody").innerHTML = rows.map((n) => `
    <tr>
      <td>${n.id_inscripcion}</td>
      <td>${n.id_estudiante}</td>
      <td>${n.id_grupo}</td>
      <td>${n.nota_final ?? "-"}</td>
      <td>${n.estado}</td>
    </tr>
  `).join("") || `<tr><td colspan="5">Sin registros</td></tr>`;
}

async function cargarFacturas() {
  const rows = await apiFetch("/facturas");
  el("facturasBody").innerHTML = rows.map((f) => `
    <tr>
      <td>${f.id_factura}</td>
      <td>${f.id_estudiante}</td>
      <td>${f.id_periodo}</td>
      <td>${f.monto}</td>
      <td>${f.estado}</td>
      <td>${f.soporte_pago_ref || "-"}</td>
      <td>${f.fecha_vencimiento}</td>
    </tr>
  `).join("") || `<tr><td colspan="7">Sin registros</td></tr>`;
}

async function cargarTodo() {
  setFeedback("globalFeedback", "Cargando datos...");
  try {
    await Promise.all([
      cargarMaterias(),
      cargarGrupos(),
      cargarInscripciones(),
      cargarNotas(),
      cargarFacturas(),
    ]);
    setFeedback("globalFeedback", "Datos sincronizados con el backend.");
  } catch (err) {
    setFeedback("globalFeedback", err.message, true);
  }
}

window.eliminarMateria = async (id) => {
  try {
    await apiFetch(`/materias/${id}`, { method: "DELETE" });
    await cargarMaterias();
    setFeedback("globalFeedback", `Materia #${id} eliminada.`);
  } catch (err) {
    setFeedback("globalFeedback", err.message, true);
  }
};

window.eliminarGrupo = async (id) => {
  try {
    await apiFetch(`/grupos/${id}`, { method: "DELETE" });
    await cargarGrupos();
    setFeedback("globalFeedback", `Grupo #${id} eliminado.`);
  } catch (err) {
    setFeedback("globalFeedback", err.message, true);
  }
};

el("loginForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  setFeedback("loginFeedback", "Autenticando...");
  state.apiUrl = el("apiUrlInput").value.trim().replace(/\/+$/, "");
  localStorage.setItem("gu_api_url", state.apiUrl);

  try {
    const data = await apiFetch("/auth/login", {
      method: "POST",
      body: JSON.stringify({
        correo: el("correoInput").value.trim(),
        password: el("passwordInput").value,
        cliente_origen: "WEB",
      }),
    });
    state.token = data.access_token;
    state.usuario = data.usuario;
    localStorage.setItem("gu_token", state.token);
    localStorage.setItem("gu_usuario", JSON.stringify(state.usuario));
    setFeedback("loginFeedback", "");
    renderSession();
  } catch (err) {
    setFeedback("loginFeedback", err.message, true);
  }
});

el("logoutBtn").addEventListener("click", () => {
  state.token = "";
  state.usuario = null;
  localStorage.removeItem("gu_token");
  localStorage.removeItem("gu_usuario");
  renderSession();
});

document.querySelectorAll(".tab").forEach((btn) => {
  btn.addEventListener("click", () => {
    document.querySelectorAll(".tab").forEach((t) => t.classList.remove("active"));
    document.querySelectorAll(".tab-panel").forEach((p) => p.classList.remove("active"));
    btn.classList.add("active");
    el(`tab-${btn.dataset.tab}`).classList.add("active");
  });
});

el("materiaForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  try {
    await apiFetch("/materias", {
      method: "POST",
      body: JSON.stringify({
        codigo_materia: el("matCodigo").value.trim(),
        nombre: el("matNombre").value.trim(),
        creditos: Number(el("matCreditos").value),
        descripcion: el("matDescripcion").value.trim() || null,
      }),
    });
    e.target.reset();
    await cargarMaterias();
    setFeedback("globalFeedback", "Materia creada.");
  } catch (err) {
    setFeedback("globalFeedback", err.message, true);
  }
});

el("grupoForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  try {
    await apiFetch("/grupos", {
      method: "POST",
      body: JSON.stringify({
        id_materia: Number(el("grpMateriaId").value),
        id_periodo: Number(el("grpPeriodoId").value),
        id_docente: Number(el("grpDocenteId").value),
        codigo_grupo: el("grpCodigo").value.trim(),
        cupo_maximo: Number(el("grpCupo").value),
        horario_texto: el("grpHorario").value.trim(),
      }),
    });
    e.target.reset();
    await cargarGrupos();
    setFeedback("globalFeedback", "Grupo creado.");
  } catch (err) {
    setFeedback("globalFeedback", err.message, true);
  }
});

el("inscripcionForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  try {
    await apiFetch("/inscripciones", {
      method: "POST",
      body: JSON.stringify({
        id_estudiante: Number(el("insEstudianteId").value),
        id_grupo: Number(el("insGrupoId").value),
        estado: el("insEstado").value.trim() || "INSCRITO",
      }),
    });
    await cargarInscripciones();
    setFeedback("globalFeedback", "Inscripción registrada.");
  } catch (err) {
    setFeedback("globalFeedback", err.message, true);
  }
});

el("notaForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const idIns = Number(el("notaInscripcionId").value);
  const estadoVal = el("notaEstado").value.trim();
  try {
    await apiFetch(`/notas/${idIns}`, {
      method: "PUT",
      body: JSON.stringify({
        nota_final: Number(el("notaValor").value),
        estado: estadoVal || null,
      }),
    });
    e.target.reset();
    await Promise.all([cargarNotas(), cargarInscripciones()]);
    setFeedback("globalFeedback", `Nota actualizada en inscripción #${idIns}.`);
  } catch (err) {
    setFeedback("globalFeedback", err.message, true);
  }
});

el("facturaCreateForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  try {
    await apiFetch("/facturas", {
      method: "POST",
      body: JSON.stringify({
        id_estudiante: Number(el("facEstudianteId").value),
        id_periodo: Number(el("facPeriodoId").value),
        monto: Number(el("facMonto").value),
        fecha_vencimiento: el("facVencimiento").value,
        estado: el("facEstado").value.trim() || "PENDIENTE",
        soporte_pago_ref: el("facSoporte").value.trim() || null,
      }),
    });
    e.target.reset();
    el("facEstado").value = "PENDIENTE";
    await cargarFacturas();
    setFeedback("globalFeedback", "Factura emitida.");
  } catch (err) {
    setFeedback("globalFeedback", err.message, true);
  }
});

el("facturaSoporteForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const idFac = Number(el("soporteFacturaId").value);
  try {
    await apiFetch(`/facturas/${idFac}`, {
      method: "PUT",
      body: JSON.stringify({
        soporte_pago_ref: el("soporteRefInput").value.trim(),
      }),
    });
    e.target.reset();
    await cargarFacturas();
    setFeedback("globalFeedback", `Soporte registrado en factura #${idFac}.`);
  } catch (err) {
    setFeedback("globalFeedback", err.message, true);
  }
});

el("refreshMateriasBtn").addEventListener("click", cargarMaterias);
el("refreshGruposBtn").addEventListener("click", cargarGrupos);
el("refreshInscripcionesBtn").addEventListener("click", cargarInscripciones);
el("refreshNotasBtn").addEventListener("click", cargarNotas);
el("refreshFacturasBtn").addEventListener("click", cargarFacturas);

renderSession();
