const DEFAULT_API_URL = "http://127.0.0.1:8000";

const TAB_META = {
  materias: {
    title: "Materias",
    subtitle: "Catálogo académico y créditos por asignatura",
  },
  grupos: {
    title: "Grupos y Asignaciones",
    subtitle: "Asigna materias a docentes, horarios, periodos y cupos",
  },
  inscripciones: {
    title: "Inscripciones",
    subtitle: "Matrícula de estudiantes en los grupos disponibles",
  },
  notas: {
    title: "Notas",
    subtitle: "Registro y consulta de calificaciones finales",
  },
  facturas: {
    title: "Facturas",
    subtitle: "Gestión financiera, estados de pago y soportes",
  },
  usuarios: {
    title: "Usuarios y Roles",
    subtitle: "Administración de cuentas institucionales, contraseñas y permisos",
  },
};

function safeParseUser() {
  try {
    return JSON.parse(localStorage.getItem("gu_usuario") || "null");
  } catch {
    return null;
  }
}

const state = {
  apiUrl: (localStorage.getItem("gu_api_url") || DEFAULT_API_URL).replace(/\/+$/, ""),
  token: localStorage.getItem("gu_token") || "",
  usuario: safeParseUser(),
  materiasById: {},
  usuariosById: {},
};

const el = (id) => document.getElementById(id);
let bannerTimer = null;

function showBanner(msg, isError = false) {
  const node = el("globalFeedback");
  if (!node) return;
  if (!msg) {
    node.classList.add("hidden");
    node.textContent = "";
    return;
  }
  node.textContent = msg;
  node.classList.toggle("error", Boolean(isError));
  node.classList.remove("hidden");

  if (bannerTimer) clearTimeout(bannerTimer);
  if (!isError) {
    bannerTimer = setTimeout(() => {
      node.classList.add("hidden");
    }, 3500);
  }
}

function setLoginFeedback(msg, isError = false) {
  const node = el("loginFeedback");
  if (!node) return;
  node.textContent = msg || "";
  node.classList.toggle("error", Boolean(isError));
}

function getRoles() {
  return new Set(state.usuario?.roles || []);
}

function isOnlyDocente() {
  const roles = getRoles();
  return roles.has("DOCENTE") && !roles.has("ADMINISTRATIVO");
}

function isOnlyEstudiante() {
  const roles = getRoles();
  return roles.has("ESTUDIANTE") && !roles.has("ADMINISTRATIVO") && !roles.has("DOCENTE");
}

function activarTab(tabName) {
  const targetTab =
    document.querySelector(`.rail-btn[data-tab="${tabName}"]:not(.hidden)`) ||
    document.querySelector(".rail-btn:not(.hidden)");
  if (!targetTab) return;

  const realName = targetTab.dataset.tab;
  document.querySelectorAll(".rail-btn").forEach((t) => t.classList.remove("active"));
  document.querySelectorAll(".tab-panel").forEach((p) => p.classList.remove("active"));
  targetTab.classList.add("active");
  const panel = el(`tab-${realName}`);
  if (panel) panel.classList.add("active");

  const meta = TAB_META[realName] || { title: realName, subtitle: "" };
  if (el("pageTitle")) {
    if (realName === "grupos" && isOnlyDocente()) {
      el("pageTitle").textContent = "Mis Asignaciones";
    } else if (realName === "grupos" && isOnlyEstudiante()) {
      el("pageTitle").textContent = "Mis Grupos";
    } else {
      el("pageTitle").textContent = meta.title;
    }
  }
  if (el("pageSubtitle")) {
    const roles = getRoles();
    const isAdmin = roles.has("ADMINISTRATIVO");
    if (realName === "materias" && !isAdmin && roles.has("DOCENTE") && roles.has("ESTUDIANTE")) {
      el("pageSubtitle").textContent = "Materias asignadas y matriculadas de tu cuenta";
    } else if (realName === "materias" && !isAdmin && roles.has("DOCENTE")) {
      el("pageSubtitle").textContent = "Materias asignadas a tu cuenta docente";
    } else if (realName === "materias" && !isAdmin && roles.has("ESTUDIANTE")) {
      el("pageSubtitle").textContent = "Materias matriculadas de tu cuenta";
    } else if (realName === "grupos" && isOnlyDocente()) {
      el("pageSubtitle").textContent = "Materias y grupos asignados a tu cuenta docente";
    } else if (realName === "grupos" && isOnlyEstudiante()) {
      el("pageSubtitle").textContent = "Grupos en los que te encuentras matriculado";
    } else {
      el("pageSubtitle").textContent = meta.subtitle;
    }
  }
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

  const activePanel = document.querySelector(".tab-panel.active");
  if (!activePanel || activePanel.classList.contains("hidden")) {
    activarTab("materias");
  } else {
    activarTab(activePanel.id.replace("tab-", ""));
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
    const err = new Error(detail);
    err.status = res.status;
    throw err;
  }
  return data;
}

function renderSession() {
  const loggedIn = Boolean(state.token && state.usuario);
  el("loginSection").classList.toggle("hidden", loggedIn);
  el("appSection").classList.toggle("hidden", !loggedIn);

  if (loggedIn) {
    showBanner("");
    const rolesTexto = (state.usuario.roles || []).join(", ") || "SIN ROL";
    const nombreMostrar = state.usuario.nombre_completo || state.usuario.correo || "Usuario";
    const correoMostrar = state.usuario.correo || "—";

    if (el("userBadge")) el("userBadge").textContent = `${correoMostrar} · ${rolesTexto}`;
    if (el("railNameText")) el("railNameText").textContent = nombreMostrar;
    if (el("railEmailText")) el("railEmailText").textContent = correoMostrar;

    applyRoleVisibility();
    cargarTodo();
  }
}

function formatMateriaLabel(idMateria) {
  const m = state.materiasById[idMateria];
  if (!m) return `#${idMateria}`;
  return `${m.codigo_materia} — ${m.nombre} (#${idMateria})`;
}

function formatUsuarioLabel(idUsuario) {
  if (idUsuario == null) return "-";
  const numId = Number(idUsuario);
  if (state.usuario && Number(state.usuario.id_usuario) === numId) {
    return `${state.usuario.nombre_completo || state.usuario.correo} (#${numId})`;
  }
  const u = state.usuariosById[numId];
  if (!u) return `#${numId}`;
  return `${u.nombre_completo} (#${numId})`;
}

async function cargarDirectorioPersonas() {
  try {
    const data = await apiFetch("/personas");
    const rows = data.personas || [];
    rows.forEach((p) => {
      const id = Number(p.id_usuario);
      state.usuariosById[id] = {
        ...(state.usuariosById[id] || {}),
        id_usuario: id,
        nombre_completo: p.nombre_completo,
        codigo_institucional: p.codigo_institucional,
      };
    });
  } catch {
    // Si no existe o no responde, se mantiene lo que haya en state.usuariosById
  }
}

async function cargarMaterias() {
  try {
    const allMaterias = await apiFetch("/materias");
    state.materiasById = {};
    allMaterias.forEach((m) => {
      state.materiasById[m.id_materia] = m;
    });

    const roles = getRoles();
    const isAdmin = roles.has("ADMINISTRATIVO");
    const isDocente = roles.has("DOCENTE");
    const isEstudiante = roles.has("ESTUDIANTE");
    const userId = Number(state.usuario?.id_usuario);

    let visibleRows = allMaterias;
    let emptyMsg = "Sin materias registradas";

    if (!isAdmin) {
      const grupos = await apiFetch("/grupos").catch(() => []);
      const grupoToMateria = new Map(
        grupos.map((g) => [Number(g.id_grupo), Number(g.id_materia)])
      );

      const allowedMateriaIds = new Set();

      if (isDocente) {
        grupos
          .filter((g) => Number(g.id_docente) === userId)
          .forEach((g) => allowedMateriaIds.add(Number(g.id_materia)));
        emptyMsg = "No tienes materias asignadas";
      }

      if (isEstudiante) {
        const inscripciones = await apiFetch("/inscripciones").catch(() => []);
        inscripciones
          .filter((ins) => Number(ins.id_estudiante) === userId)
          .forEach((ins) => {
            const idMat = grupoToMateria.get(Number(ins.id_grupo));
            if (idMat != null) allowedMateriaIds.add(idMat);
          });
        if (!isDocente) {
          emptyMsg = "No tienes materias matriculadas";
        }
      }

      visibleRows = allMaterias.filter((m) => allowedMateriaIds.has(Number(m.id_materia)));
    }

    el("materiasBody").innerHTML = visibleRows.map((m) => `
      <tr>
        <td><strong>#${m.id_materia}</strong></td>
        <td><span class="pill">${m.codigo_materia}</span></td>
        <td>${m.nombre}</td>
        <td>${m.creditos}</td>
        <td>${isAdmin ? `<button class="btn btn-danger" onclick="eliminarMateria(${m.id_materia})">Eliminar</button>` : "-"}</td>
      </tr>
    `).join("") || `<tr><td colspan="5">${emptyMsg}</td></tr>`;
  } catch {
    el("materiasBody").innerHTML = `<tr><td colspan="5">Sin materias disponibles</td></tr>`;
  }
}

async function cargarGrupos() {
  try {
    let rows = await apiFetch("/grupos");
    const roles = getRoles();
    const isAdmin = roles.has("ADMINISTRATIVO");
    const isDocente = roles.has("DOCENTE");
    const isEstudiante = roles.has("ESTUDIANTE");
    const userId = Number(state.usuario?.id_usuario);

    let emptyMsg = "Sin grupos registrados";

    if (!isAdmin) {
      const allowedGroupIds = new Set();

      if (isDocente) {
        rows
          .filter((g) => Number(g.id_docente) === userId)
          .forEach((g) => allowedGroupIds.add(Number(g.id_grupo)));
        emptyMsg = "No tienes grupos asignados";
      }

      if (isEstudiante) {
        const inscripciones = await apiFetch("/inscripciones").catch(() => []);
        inscripciones
          .filter((ins) => Number(ins.id_estudiante) === userId)
          .forEach((ins) => allowedGroupIds.add(Number(ins.id_grupo)));
        if (!isDocente) {
          emptyMsg = "No tienes grupos matriculados";
        }
      }

      rows = rows.filter((g) => allowedGroupIds.has(Number(g.id_grupo)));
    }

    el("gruposBody").innerHTML = rows.map((g) => `
      <tr>
        <td><strong>#${g.id_grupo}</strong></td>
        <td>${formatMateriaLabel(g.id_materia)}</td>
        <td><span class="pill">${g.codigo_grupo}</span></td>
        <td>${formatUsuarioLabel(g.id_docente)}</td>
        <td>#${g.id_periodo}</td>
        <td>${g.cupo_maximo}</td>
        <td>${g.horario_texto}</td>
        <td>${isAdmin ? `<button class="btn btn-danger" onclick="eliminarGrupo(${g.id_grupo})">Eliminar</button>` : "-"}</td>
      </tr>
    `).join("") || `<tr><td colspan="8">${emptyMsg}</td></tr>`;
  } catch {
    el("gruposBody").innerHTML = `<tr><td colspan="8">No se pudieron cargar los grupos</td></tr>`;
  }
}

async function cargarInscripciones() {
  try {
    const rows = await apiFetch("/inscripciones");
    el("inscripcionesBody").innerHTML = rows.map((i) => `
      <tr>
        <td><strong>#${i.id_inscripcion}</strong></td>
        <td>${formatUsuarioLabel(i.id_estudiante)}</td>
        <td>#${i.id_grupo}</td>
        <td><span class="pill">${i.estado}</span></td>
        <td>${i.nota_final ?? "-"}</td>
      </tr>
    `).join("") || `<tr><td colspan="5">Sin inscripciones registradas</td></tr>`;
  } catch {
    el("inscripcionesBody").innerHTML = `<tr><td colspan="5">Sin inscripciones disponibles</td></tr>`;
  }
}

async function cargarNotas() {
  try {
    const rows = await apiFetch("/notas");
    el("notasBody").innerHTML = rows.map((n) => `
      <tr>
        <td><strong>#${n.id_inscripcion}</strong></td>
        <td>${formatUsuarioLabel(n.id_estudiante)}</td>
        <td>#${n.id_grupo}</td>
        <td><strong>${n.nota_final ?? "-"}</strong></td>
        <td><span class="pill">${n.estado}</span></td>
      </tr>
    `).join("") || `<tr><td colspan="5">Sin calificaciones registradas</td></tr>`;
  } catch {
    el("notasBody").innerHTML = `<tr><td colspan="5">Sin calificaciones disponibles</td></tr>`;
  }
}

async function cargarFacturas() {
  try {
    const rows = await apiFetch("/facturas");
    el("facturasBody").innerHTML = rows.map((f) => `
      <tr>
        <td><strong>#${f.id_factura}</strong></td>
        <td>${formatUsuarioLabel(f.id_estudiante)}</td>
        <td>#${f.id_periodo}</td>
        <td>$${Number(f.monto).toLocaleString("es-CO")}</td>
        <td><span class="pill">${f.estado}</span></td>
        <td>${f.soporte_pago_ref || "-"}</td>
        <td>${f.fecha_vencimiento}</td>
      </tr>
    `).join("") || `<tr><td colspan="7">Sin facturas registradas para este usuario</td></tr>`;
  } catch {
    el("facturasBody").innerHTML = `<tr><td colspan="7">Sin facturas disponibles</td></tr>`;
  }
}

async function cargarUsuarios() {
  if (!getRoles().has("ADMINISTRATIVO")) return;
  try {
    const data = await apiFetch("/usuarios");
    const rows = data.usuarios || [];
    rows.forEach((u) => {
      const id = Number(u.id_usuario);
      state.usuariosById[id] = {
        ...(state.usuariosById[id] || {}),
        ...u,
        id_usuario: id,
      };
    });

    el("usuariosBody").innerHTML = rows.map((u) => `
      <tr>
        <td><strong>#${u.id_usuario}</strong></td>
        <td>${u.codigo_institucional}</td>
        <td>${u.nombre_completo}</td>
        <td>${u.correo}</td>
        <td>${(u.roles || []).map((r) => `<span class="pill">${r}</span>`).join(" ") || "-"}</td>
        <td>${u.activo ? "Sí" : "No"}</td>
      </tr>
    `).join("") || `<tr><td colspan="6">Sin usuarios registrados</td></tr>`;
  } catch {
    el("usuariosBody").innerHTML = `<tr><td colspan="6">Sin usuarios disponibles</td></tr>`;
  }
}

async function cargarTodo() {
  await cargarDirectorioPersonas();
  await cargarMaterias();
  if (getRoles().has("ADMINISTRATIVO")) {
    await cargarUsuarios();
  }
  await Promise.all([
    cargarGrupos(),
    cargarInscripciones(),
    cargarNotas(),
    cargarFacturas(),
  ]);
}

window.eliminarMateria = async (id) => {
  try {
    await apiFetch(`/materias/${id}`, { method: "DELETE" });
    await cargarMaterias();
    showBanner(`Materia #${id} eliminada.`);
  } catch (err) {
    showBanner(err.message, true);
  }
};

window.eliminarGrupo = async (id) => {
  try {
    await apiFetch(`/grupos/${id}`, { method: "DELETE" });
    await cargarGrupos();
    showBanner(`Grupo #${id} eliminado.`);
  } catch (err) {
    showBanner(err.message, true);
  }
};

el("loginForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const btn = el("loginSubmitBtn");
  if (btn) btn.disabled = true;
  setLoginFeedback("Autenticando...");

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
    setLoginFeedback("");
    renderSession();
  } catch (err) {
    setLoginFeedback(err.message || "Error al iniciar sesión", true);
  } finally {
    if (btn) btn.disabled = false;
  }
});

el("logoutBtn").addEventListener("click", () => {
  state.token = "";
  state.usuario = null;
  localStorage.removeItem("gu_token");
  localStorage.removeItem("gu_usuario");
  showBanner("");
  renderSession();
});

document.querySelectorAll(".rail-btn").forEach((btn) => {
  btn.addEventListener("click", () => activarTab(btn.dataset.tab));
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
    showBanner("Materia creada correctamente.");
  } catch (err) {
    showBanner(err.message, true);
  }
});

el("grupoForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  try {
    const creado = await apiFetch("/grupos", {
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
    showBanner(`Materia asignada al docente en grupo #${creado.id_grupo}.`);
  } catch (err) {
    showBanner(err.message, true);
  }
});

el("grupoReasignarForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const idGrupo = Number(el("reasigGrupoId").value);
  const body = {};
  if (el("reasigDocenteId").value) body.id_docente = Number(el("reasigDocenteId").value);
  if (el("reasigMateriaId").value) body.id_materia = Number(el("reasigMateriaId").value);
  if (el("reasigHorario").value.trim()) body.horario_texto = el("reasigHorario").value.trim();

  try {
    await apiFetch(`/grupos/${idGrupo}`, {
      method: "PUT",
      body: JSON.stringify(body),
    });
    e.target.reset();
    await cargarGrupos();
    showBanner(`Grupo #${idGrupo} actualizado.`);
  } catch (err) {
    showBanner(err.message, true);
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
    showBanner("Inscripción registrada.");
  } catch (err) {
    showBanner(err.message, true);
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
    showBanner(`Nota actualizada en inscripción #${idIns}.`);
  } catch (err) {
    showBanner(err.message, true);
  }
});

el("facturaCreateForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  try {
    const creada = await apiFetch("/facturas", {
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
    showBanner(`Factura #${creada.id_factura} emitida.`);
  } catch (err) {
    showBanner(err.message, true);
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
    showBanner(`Soporte registrado en factura #${idFac}.`);
  } catch (err) {
    showBanner(err.message, true);
  }
});

el("usuarioCreateForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const rolesSeleccionados = Array.from(
    document.querySelectorAll('#usrRolesChecks input[type="checkbox"]:checked')
  ).map((chk) => chk.value);

  if (!rolesSeleccionados.length) {
    showBanner("Selecciona al menos un rol para el nuevo usuario.", true);
    return;
  }

  try {
    const creado = await apiFetch("/usuarios", {
      method: "POST",
      body: JSON.stringify({
        codigo_institucional: el("usrCodigo").value.trim(),
        correo: el("usrCorreo").value.trim(),
        nombre_completo: el("usrNombre").value.trim(),
        password: el("usrPassword").value,
        telefono: el("usrTelefono").value.trim() || null,
        direccion: el("usrDireccion").value.trim() || null,
        contacto_emergencia: el("usrEmergencia").value.trim() || null,
        roles: rolesSeleccionados,
      }),
    });
    e.target.reset();
    await cargarUsuarios();
    showBanner(`Usuario #${creado.id_usuario} (${creado.correo}) creado.`);
  } catch (err) {
    showBanner(err.message, true);
  }
});

el("usuarioPasswordForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const idUsr = Number(el("pwdUsuarioId").value);
  try {
    await apiFetch(`/usuarios/${idUsr}/password`, {
      method: "PUT",
      body: JSON.stringify({
        password: el("pwdNueva").value,
      }),
    });
    e.target.reset();
    showBanner(`Contraseña actualizada para usuario #${idUsr}.`);
  } catch (err) {
    showBanner(err.message, true);
  }
});

el("usuarioRolesForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const idUsr = Number(el("rolUsuarioId").value);
  const rolesLista = el("rolListaInput")
    .value.split(",")
    .map((r) => r.trim().toUpperCase())
    .filter(Boolean);

  try {
    const res = await apiFetch(`/usuarios/${idUsr}/roles`, {
      method: "PUT",
      body: JSON.stringify({ roles: rolesLista }),
    });
    e.target.reset();
    await cargarUsuarios();
    showBanner(`Roles de usuario #${idUsr} actualizados: ${(res.roles || []).join(", ")}.`);
  } catch (err) {
    showBanner(err.message, true);
  }
});

el("refreshMateriasBtn").addEventListener("click", cargarMaterias);
el("refreshGruposBtn").addEventListener("click", cargarGrupos);
el("refreshInscripcionesBtn").addEventListener("click", cargarInscripciones);
el("refreshNotasBtn").addEventListener("click", cargarNotas);
el("refreshFacturasBtn").addEventListener("click", cargarFacturas);
el("refreshUsuariosBtn").addEventListener("click", cargarUsuarios);

renderSession();
