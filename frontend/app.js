const DEFAULT_API_URL = "http://127.0.0.1:8000";
const VALOR_CREDITO_ESTIMADO = 180000;

const SEMESTRE_POR_CODIGO = {
  "709466": 1, "706051": 1, "709465": 1, "706047": 1, "706123": 1,
  "709523": 2, "706136": 2, "706129": 2, "706048": 2, "706058": 2,
  "706148": 3, "706132": 3, "709753": 3, "706119": 3, "707641": 3, "706121": 3, "BD-301": 3,
  "ADM-401": 4, "MAT-402": 4, "MAT-403": 4, "ING-402": 4, "SIS-405": 4, "706126": 4,
  "SIS-501": 5, "A-202": 5, "ING-503": 5, "WSM-101": 5, "MAT-505": 5, "SIS-506": 5,
  "SEG-601": 6, "IA-602": 6, "AMB-603": 6, "ING-604": 6, "UX-605": 6, "DAT-606": 6, "R-501": 6,
  "ELE-701": 7, "IOT-702": 7, "LEG-703": 7, "EMP-704": 7, "PRY-705": 7, "ARQ-706": 7,
  "INS-801": 8, "ELE-802": 8, "OPT-803": 8, "GOB-804": 8, "TGR-805": 8,
  "ELE-901": 9, "ARQ-902": 9, "CLD-903": 9, "OPT-904": 9, "TGR-905": 9,
};

function inferSemestre(materia) {
  if (!materia) return 1;
  const code = String(materia.codigo_materia || "").trim().toUpperCase();
  if (SEMESTRE_POR_CODIGO[code]) return SEMESTRE_POR_CODIGO[code];
  if (materia.semestre) return Number(materia.semestre);
  return 1;
}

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
  materias: [],
  grupos: [],
  inscripciones: [],
  materiasById: {},
  usuariosById: {},
  selectedDocenteGrupoId: null,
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

function getStudentSemestre() {
  const userId = Number(state.usuario?.id_usuario);
  const persona = state.usuariosById[userId];
  const sem = Number(persona?.semestre_actual ?? state.usuario?.semestre_actual ?? 1);
  return sem >= 1 ? sem : 1;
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
    } else if (realName === "inscripciones" && isOnlyEstudiante()) {
      el("pageTitle").textContent = "Nueva Matrícula";
    } else if (realName === "inscripciones" && isOnlyDocente()) {
      el("pageTitle").textContent = "Estudiantes Inscritos";
    } else if (realName === "notas" && isOnlyDocente()) {
      el("pageTitle").textContent = "Calificar por Materia";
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
      el("pageSubtitle").textContent = `Materias matriculadas (Semestre ${getStudentSemestre()})`;
    } else if (realName === "grupos" && isOnlyDocente()) {
      el("pageSubtitle").textContent = "Materias y grupos asignados a tu cuenta docente";
    } else if (realName === "grupos" && isOnlyEstudiante()) {
      el("pageSubtitle").textContent = `Grupos matriculados (Semestre ${getStudentSemestre()})`;
    } else if (realName === "inscripciones" && isOnlyEstudiante()) {
      el("pageSubtitle").textContent = `Plan de 9 semestres — Disponibles en Semestre ${getStudentSemestre()}`;
    } else if (realName === "inscripciones" && isOnlyDocente()) {
      el("pageSubtitle").textContent = "Estudiantes inscritos en las materias asignadas a tu cuenta";
    } else if (realName === "notas" && isOnlyDocente()) {
      el("pageSubtitle").textContent = "Selecciona una materia asignada y califica de 1.0 a 5.0";
    } else {
      el("pageSubtitle").textContent = meta.subtitle;
    }
  }
}

function applyRoleVisibility() {
  const roles = getRoles();
  const isAdmin = roles.has("ADMINISTRATIVO");
  const isStaff = isAdmin || roles.has("DOCENTE");
  const isEstudiante = roles.has("ESTUDIANTE");
  const isDocenteSolo = isOnlyDocente();
  const sem = getStudentSemestre();

  document.querySelectorAll(".admin-only").forEach((node) => {
    node.classList.toggle("hidden", !isAdmin);
  });
  document.querySelectorAll(".staff-only").forEach((node) => {
    node.classList.toggle("hidden", !isStaff);
  });

  if (el("inscripcionFormPanel")) {
    el("inscripcionFormPanel").classList.toggle("hidden", isDocenteSolo);
  }
  if (el("inscripcionesTableTitle")) {
    el("inscripcionesTableTitle").textContent = isDocenteSolo
      ? "Estudiantes en mis materias asignadas"
      : "Inscripciones";
  }

  const usaWorkspaceNotas = isDocenteSolo || isAdmin;
  if (el("staffNotasWorkspace")) {
    el("staffNotasWorkspace").classList.toggle("hidden", !usaWorkspaceNotas);
  }
  if (el("staffNotasPaso1Title")) {
    el("staffNotasPaso1Title").textContent = isAdmin
      ? "1. Selecciona una materia existente"
      : "1. Selecciona una materia asignada";
  }
  if (el("staffNotasPaso1Sub")) {
    el("staffNotasPaso1Sub").textContent = isAdmin
      ? "Elige cualquiera de las materias/grupos del sistema para registrar o modificar notas (1.0 a 5.0)."
      : "Elige la asignatura en la que deseas registrar o actualizar notas (1.0 a 5.0).";
  }
  if (el("defaultNotasGrid")) {
    el("defaultNotasGrid").classList.toggle("hidden", isDocenteSolo || isAdmin);
  }

  if (el("inscripcionFormTitle")) {
    el("inscripcionFormTitle").textContent = isEstudiante && !isAdmin
      ? "Nueva Matrícula"
      : `Nueva inscripción`;
  }

  if (el("semestreEstudianteInfo")) {
    if (isEstudiante && !isAdmin) {
      el("semestreEstudianteInfo").textContent = `Semestre actual a cursar: Semestre ${sem} (solo puedes matricular asignaturas de este semestre).`;
    } else {
      el("semestreEstudianteInfo").textContent = "";
    }
  }

  if (el("planEstudiosPanel")) {
    el("planEstudiosPanel").classList.toggle("hidden", !(isEstudiante && !isAdmin));
  }

  if (el("matriculaFacturaBox")) {
    el("matriculaFacturaBox").classList.toggle("hidden", !(isEstudiante && !isAdmin));
  }

  if (state.usuario?.id_usuario && isEstudiante && !isAdmin) {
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

function formatGrupoCorto(idGrupo) {
  const g = state.grupos.find((item) => Number(item.id_grupo) === Number(idGrupo));
  if (!g) return `#${idGrupo}`;
  const m = state.materiasById[Number(g.id_materia)];
  const matLabel = m ? `${m.codigo_materia} — ${m.nombre}` : `Materia #${g.id_materia}`;
  return `${matLabel} (${g.codigo_grupo}, #${idGrupo})`;
}

function formatUsuarioLabel(idUsuario) {
  if (idUsuario == null) return "-";
  const numId = Number(idUsuario);
  const u = state.usuariosById[numId];
  if (u) return `${u.nombre_completo} (#${numId})`;
  if (state.usuario && Number(state.usuario.id_usuario) === numId) {
    return `${state.usuario.nombre_completo || state.usuario.correo} (#${numId})`;
  }
  return `#${numId}`;
}

function getSemestreUsuarioLabel(idUsuario) {
  if (idUsuario == null) return "Sem. 1";
  const numId = Number(idUsuario);
  const u = state.usuariosById[numId];
  const sem = Number(u?.semestre_actual ?? (Number(state.usuario?.id_usuario) === numId ? state.usuario?.semestre_actual : 1) ?? 1);
  return `Sem. ${sem >= 1 ? sem : 1}`;
}

function calcularEstadoPorNota(nota) {
  const n = Number(nota);
  if (Number.isNaN(n)) return "-";
  return n >= 3.0 ? "APROBADO" : "REPROBADO";
}

function sanitizePdfText(txt) {
  return String(txt || "")
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .replace(/[^\x20-\x7E]/g, " ")
    .replace(/([()\\])/g, "\\$1");
}

function descargarFacturaPdf(factura, creditos, semestre) {
  const idFactura = factura?.id_factura ?? "NUEVA";
  const montoNum = Number(factura?.monto ?? creditos * VALOR_CREDITO_ESTIMADO);
  const montoStr = `$ ${montoNum.toLocaleString("es-CO")} COP`;
  const fechaEmision = factura?.fecha_emision
    ? String(factura.fecha_emision).slice(0, 10)
    : new Date().toISOString().slice(0, 10);
  const fechaVence = factura?.fecha_vencimiento
    ? String(factura.fecha_vencimiento).slice(0, 10)
    : "15 dias";
  const nombreEst = state.usuario?.nombre_completo || state.usuario?.correo || "Estudiante";
  const codigoEst = state.usuario?.codigo_institucional || `ID-${state.usuario?.id_usuario || ""}`;
  const codigoBarrasStr = `FAC-${String(idFactura).padStart(6, "0")}-SEM${semestre}-${creditos}CR`;

  const lines = [];

  const fmtCop = (val) => {
    const num = Number(val || 0);
    if (!Number.isFinite(num)) return "$ 0 COP";
    return "$ " + Math.round(num).toString().replace(/\B(?=(\d{3})+(?!\d))/g, ".") + " COP";
  };

  const creditosNum = Number(creditos || 0);
  const valorCredNum = 180000;
  const subtotalNum = creditosNum > 0 ? creditosNum * valorCredNum : Number(factura?.monto || 0);
  const descuentoNum = 0;
  const otrosCargosNum = 0;
  const totalNum = Number(factura?.monto || (subtotalNum - descuentoNum + otrosCargosNum));
  const estadoStr = String(factura?.estado || "PENDIENTE").toUpperCase();

  // 1. Encabezado principal, linea y subtitulo con buen respiro
  lines.push("BT");
  lines.push("/F1 15 Tf");
  lines.push("50 748 Td");
  lines.push("(FACTURACION / GESTION DE CAMPUS) Tj");
  lines.push("ET");

  lines.push("0.18 0.25 0.36 RG");
  lines.push("1.2 w");
  lines.push("50 732 m 562 732 l S");

  lines.push("BT");
  lines.push("/F1 10 Tf");
  lines.push("50 714 Td");
  lines.push(`(${sanitizePdfText("FACTURA DE MATRICULA ACADEMICA - INGENIERIA DE SISTEMAS")}) Tj`);
  lines.push("ET");

  // 2. Recuadro de datos generales y del estudiante (y: 602 a 698)
  lines.push("0.75 0.78 0.82 RG");
  lines.push("0.8 w");
  lines.push("50 602 512 96 re S");

  lines.push("BT");
  lines.push("/F1 10 Tf");
  lines.push("62 679 Td");
  lines.push(`(${sanitizePdfText(`Factura Nro: #${idFactura}`)}) Tj`);
  lines.push("ET");

  lines.push("BT");
  lines.push("/F1 10 Tf");
  lines.push("295 679 Td");
  lines.push(`(${sanitizePdfText(`Fecha emision: ${fechaEmision || fechaVence || "N/A"}`)}) Tj`);
  lines.push("ET");

  lines.push("BT");
  lines.push("/F1 10 Tf");
  lines.push("62 659 Td");
  lines.push(`(${sanitizePdfText(`Estudiante: ${nombreEst} (${codigoEst})`)}) Tj`);
  lines.push("ET");

  lines.push("BT");
  lines.push("/F1 10 Tf");
  lines.push("62 639 Td");
  lines.push(`(${sanitizePdfText(`Semestre: ${semestre}`)}) Tj`);
  lines.push("ET");

  lines.push("BT");
  lines.push("/F1 10 Tf");
  lines.push("195 639 Td");
  lines.push(`(${sanitizePdfText(`Fecha vencimiento: ${fechaVence}`)}) Tj`);
  lines.push("ET");

  lines.push("BT");
  lines.push("/F1 10 Tf");
  lines.push("420 639 Td");
  lines.push(`(${sanitizePdfText(`Estado: ${estadoStr}`)}) Tj`);
  lines.push("ET");

  lines.push("BT");
  lines.push("/F1 10 Tf");
  lines.push("62 619 Td");
  lines.push(`(${sanitizePdfText(`Creditos matriculados: ${creditos}`)}) Tj`);
  lines.push("ET");

  lines.push("BT");
  lines.push("/F1 10 Tf");
  lines.push("295 619 Td");
  lines.push(`(${sanitizePdfText(`Valor por credito: ${fmtCop(valorCredNum)}`)}) Tj`);
  lines.push("ET");

  // 3. Recuadro de liquidacion / totales (y: 472 a 584)
  lines.push("0.95 0.96 0.98 rg");
  lines.push("50 472 512 112 re f");
  lines.push("0.75 0.78 0.82 RG");
  lines.push("0.8 w");
  lines.push("50 472 512 112 re S");
  lines.push("62 502 m 550 502 l S");

  lines.push("0 0 0 rg");
  lines.push("BT");
  lines.push("/F1 10 Tf");
  lines.push("62 566 Td");
  lines.push("(CONCEPTO) Tj");
  lines.push("ET");

  lines.push("BT");
  lines.push("/F1 10 Tf");
  lines.push("420 566 Td");
  lines.push("(VALOR) Tj");
  lines.push("ET");

  lines.push("BT");
  lines.push("/F1 10 Tf");
  lines.push("62 546 Td");
  lines.push(`(${sanitizePdfText(`Subtotal matricula (${creditos} creditos)`)}) Tj`);
  lines.push("ET");

  lines.push("BT");
  lines.push("/F1 10 Tf");
  lines.push("420 546 Td");
  lines.push(`(${sanitizePdfText(fmtCop(subtotalNum))}) Tj`);
  lines.push("ET");

  lines.push("BT");
  lines.push("/F1 10 Tf");
  lines.push("62 528 Td");
  lines.push("(Descuentos aplicados) Tj");
  lines.push("ET");

  lines.push("BT");
  lines.push("/F1 10 Tf");
  lines.push("420 528 Td");
  lines.push(`(${sanitizePdfText(fmtCop(descuentoNum))}) Tj`);
  lines.push("ET");

  lines.push("BT");
  lines.push("/F1 10 Tf");
  lines.push("62 510 Td");
  lines.push("(Otros cargos / derechos) Tj");
  lines.push("ET");

  lines.push("BT");
  lines.push("/F1 10 Tf");
  lines.push("420 510 Td");
  lines.push(`(${sanitizePdfText(fmtCop(otrosCargosNum))}) Tj`);
  lines.push("ET");

  lines.push("BT");
  lines.push("/F1 12 Tf");
  lines.push("62 484 Td");
  lines.push(`(${sanitizePdfText(`TOTAL A PAGAR (${estadoStr})`)}) Tj`);
  lines.push("ET");

  lines.push("BT");
  lines.push("/F1 12 Tf");
  lines.push("420 484 Td");
  lines.push(`(${sanitizePdfText(fmtCop(totalNum))}) Tj`);
  lines.push("ET");

  // 4. Codigo de barras y texto inferior separados con claridad
  lines.push("BT");
  lines.push("/F1 9 Tf");
  lines.push("50 444 Td");
  lines.push(`(${sanitizePdfText(`Codigo de barras de control: ${codigoBarrasStr}`)}) Tj`);
  lines.push("ET");

  let xPos = 50;
  const barTop = 428;
  const barHeight = 44;
  const pattern = "213122131123121321132211312132123112231213112231";
  for (let i = 0; i < pattern.length; i++) {
    const w = Number(pattern[i]) * 2.1;
    if (i % 2 === 0) {
      lines.push(`${xPos.toFixed(1)} ${barTop - barHeight} ${w.toFixed(1)} ${barHeight} re f`);
    }
    xPos += w + 1.2;
  }

  lines.push("BT");
  lines.push("/F1 9 Tf");
  lines.push(`50 ${barTop - barHeight - 15} Td`);
  lines.push(`(${sanitizePdfText(`* ${codigoBarrasStr} *`)}) Tj`);
  lines.push("ET");

  lines.push("BT");
  lines.push("/F1 8 Tf");
  lines.push(`50 ${barTop - barHeight - 31} Td`);
  lines.push("(Documento generado por Gestion de Campus - Comprobante de liquidacion academica.) Tj");
  lines.push("ET");

  const streamContent = lines.join("\n");
  const objects = [];
  objects.push("1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj");
  objects.push("2 0 obj << /Type /Pages /Kids [3 0 R] /Count 1 >> endobj");
  objects.push("3 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >> endobj");
  objects.push("4 0 obj << /Type /Font /Subtype /Type1 /BaseFont /Helvetica >> endobj");
  objects.push(`5 0 obj << /Length ${streamContent.length} >> stream\n${streamContent}\nendstream endobj`);

  let pdf = "%PDF-1.4\n";
  const offsets = [0];
  for (const obj of objects) {
    offsets.push(pdf.length);
    pdf += obj + "\n";
  }
  const xrefStart = pdf.length;
  pdf += `xref\n0 ${objects.length + 1}\n`;
  pdf += "0000000000 65535 f \n";
  for (let i = 1; i < offsets.length; i++) {
    pdf += String(offsets[i]).padStart(10, "0") + " 00000 n \n";
  }
  pdf += `trailer << /Size ${objects.length + 1} /Root 1 0 R >>\nstartxref\n${xrefStart}\n%%EOF`;

  const blob = new Blob([pdf], { type: "application/pdf" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = `factura-matricula-${idFactura}.pdf`;
  document.body.appendChild(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1500);
}

function renderPlanEstudiosEstudiante() {
  const box = el("planSemestresBox");
  if (!box) return;

  const semActual = getStudentSemestre();
  const userId = Number(state.usuario?.id_usuario);
  const gruposByMateria = new Map();
  state.grupos.forEach((g) => {
    const idMat = Number(g.id_materia);
    if (!gruposByMateria.has(idMat)) gruposByMateria.set(idMat, g);
  });

  const inscritosGrupoIds = new Set(
    state.inscripciones
      .filter((i) => Number(i.id_estudiante) === userId)
      .map((i) => Number(i.id_grupo))
  );

  let html = "";
  for (let s = 1; s <= 9; s++) {
    const materiasSem = state.materias.filter((m) => inferSemestre(m) === s);
    const isCurrent = s === semActual;
    const isLocked = s !== semActual;

    const cursosHtml = materiasSem.map((m) => {
      const grupo = gruposByMateria.get(Number(m.id_materia));
      const yaInscrito = grupo && inscritosGrupoIds.has(Number(grupo.id_grupo));
      let actionHtml = `<span class="sem-badge">Bloqueado</span>`;

      if (yaInscrito) {
        actionHtml = `<span class="pill">Matriculada</span>`;
      } else if (isCurrent && grupo) {
        actionHtml = `<button type="button" class="btn btn-accent btn-sm" onclick="seleccionarGrupoMatricula(${grupo.id_grupo})">Matricular (Grupo #${grupo.id_grupo})</button>`;
      } else if (isCurrent && !grupo) {
        actionHtml = `<span class="sem-badge">Sin grupo abierto</span>`;
      }

      return `
        <div class="sem-course-row">
          <div>
            <strong>${m.codigo_materia}</strong> — ${m.nombre} <span class="muted-note">(${m.creditos} cr.)</span>
          </div>
          <div>${actionHtml}</div>
        </div>
      `;
    }).join("") || `<div class="muted-note">Sin materias registradas en este semestre.</div>`;

    html += `
      <div class="sem-card ${isCurrent ? "current-sem" : ""} ${isLocked ? "locked-sem" : ""}">
        <div class="sem-head">
          <span class="sem-title">Semestre ${s}</span>
          <span class="sem-badge">${isCurrent ? "Semestre actual (Disponible)" : "No disponible"}</span>
        </div>
        ${cursosHtml}
      </div>
    `;
  }

  box.innerHTML = html;
  actualizarResumenMatricula();
}

function actualizarResumenMatricula() {
  const resumenNode = el("resumenMatriculaTexto");
  if (!resumenNode) return;

  const userId = Number(state.usuario?.id_usuario);
  const semActual = getStudentSemestre();
  const grupoById = new Map(state.grupos.map((g) => [Number(g.id_grupo), g]));
  const misInsc = state.inscripciones.filter((i) => Number(i.id_estudiante) === userId);

  let creditos = 0;
  misInsc.forEach((ins) => {
    const g = grupoById.get(Number(ins.id_grupo));
    const mat = g ? state.materiasById[Number(g.id_materia)] : null;
    if (mat) creditos += Number(mat.creditos || 0);
  });

  if (creditos <= 0) {
    creditos = state.materias
      .filter((m) => inferSemestre(m) === semActual)
      .reduce((acc, m) => acc + Number(m.creditos || 0), 0) || 15;
  }

  const estimado = creditos * VALOR_CREDITO_ESTIMADO;
  resumenNode.textContent = `Semestre ${semActual} — ${creditos} créditos estimados — Valor total aproximado: $${estimado.toLocaleString("es-CO")}`;
}

window.seleccionarGrupoMatricula = (idGrupo) => {
  if (el("insGrupoId")) {
    el("insGrupoId").value = idGrupo;
    el("insGrupoId").focus();
    showBanner(`Grupo #${idGrupo} seleccionado. Haz clic en "Inscribir" para confirmar tu matrícula.`);
  }
};

function renderDocenteNotasWorkspace() {
  const isAdmin = getRoles().has("ADMINISTRATIVO");
  if (!isOnlyDocente() && !isAdmin) return;
  const userId = Number(state.usuario?.id_usuario);
  const misGrupos = isAdmin
    ? state.grupos
    : state.grupos.filter((g) => Number(g.id_docente) === userId);
  const grid = el("docenteMateriasGrid");
  if (!grid) return;

  if (!misGrupos.length) {
    grid.innerHTML = `<p class="muted-note">${isAdmin ? "No hay materias/grupos registrados en el sistema." : "No tienes materias asignadas en este momento."}</p>`;
    el("docenteCalificacionPanel")?.classList.add("hidden");
    return;
  }

  if (!state.selectedDocenteGrupoId || !misGrupos.some((g) => Number(g.id_grupo) === Number(state.selectedDocenteGrupoId))) {
    state.selectedDocenteGrupoId = Number(misGrupos[0].id_grupo);
  }

  grid.innerHTML = misGrupos.map((g) => {
    const m = state.materiasById[Number(g.id_materia)];
    const inscritosCount = state.inscripciones.filter((i) => Number(i.id_grupo) === Number(g.id_grupo)).length;
    const isSelected = Number(g.id_grupo) === Number(state.selectedDocenteGrupoId);
    const semLabel = m ? `Sem. ${inferSemestre(m)}` : "";
    return `
      <div class="docente-mat-card ${isSelected ? "selected" : ""}" onclick="seleccionarMateriaDocente(${g.id_grupo})">
        <div>
          <span class="pill">${m ? m.codigo_materia : `Grupo #${g.id_grupo}`}</span>
          ${semLabel ? `<span class="pill">${semLabel}</span>` : ""}
          <h4 style="margin: 0.45rem 0 0.2rem;">${m ? m.nombre : `Materia #${g.id_materia}`}</h4>
          <p class="muted-note" style="margin:0;">Grupo ${g.codigo_grupo} &middot; ${inscritosCount} estudiante(s)</p>
        </div>
        <button type="button" class="btn ${isSelected ? "btn-accent" : "btn-subtle"} btn-sm">
          ${isSelected ? "Seleccionada" : "Calificar materia"}
        </button>
      </div>
    `;
  }).join("");

  renderEstudiantesDeMateriaDocente(state.selectedDocenteGrupoId);
}

window.seleccionarMateriaDocente = (idGrupo) => {
  state.selectedDocenteGrupoId = Number(idGrupo);
  renderDocenteNotasWorkspace();
};

function renderEstudiantesDeMateriaDocente(idGrupo) {
  const panel = el("docenteCalificacionPanel");
  const tbody = el("docenteEstudiantesNotasBody");
  if (!panel || !tbody) return;

  const grupo = state.grupos.find((g) => Number(g.id_grupo) === Number(idGrupo));
  if (!grupo) {
    panel.classList.add("hidden");
    return;
  }

  const mat = state.materiasById[Number(grupo.id_materia)];
  if (el("materiaSeleccionadaTitulo")) {
    el("materiaSeleccionadaTitulo").textContent = mat
      ? `${mat.codigo_materia} — ${mat.nombre} (${grupo.codigo_grupo})`
      : `Grupo #${idGrupo}`;
  }

  const inscritos = state.inscripciones.filter((i) => Number(i.id_grupo) === Number(idGrupo));
  panel.classList.remove("hidden");

  if (!inscritos.length) {
    tbody.innerHTML = `<tr><td colspan="6">No hay estudiantes inscritos en esta materia.</td></tr>`;
    return;
  }

  tbody.innerHTML = inscritos.map((ins) => {
    const rawNota = ins.nota_final != null && ins.nota_final !== "" ? Number(ins.nota_final) : "";
    const estadoCalc = rawNota !== "" ? calcularEstadoPorNota(rawNota) : (ins.estado || "PENDIENTE");
    const badgeClass = estadoCalc === "APROBADO"
      ? "pill estado-aprobado"
      : (estadoCalc === "REPROBADO" ? "pill estado-reprobado" : "pill");

    return `
      <tr data-ins-id="${ins.id_inscripcion}">
        <td><strong>#${ins.id_inscripcion}</strong></td>
        <td>${formatUsuarioLabel(ins.id_estudiante)}</td>
        <td><span class="pill">${getSemestreUsuarioLabel(ins.id_estudiante)}</span></td>
        <td>
          <input
            type="number"
            class="nota-input"
            id="notaInput-${ins.id_inscripcion}"
            min="1"
            max="5"
            step="0.1"
            value="${rawNota}"
            placeholder="1.0 - 5.0"
            oninput="previewEstadoFila(${ins.id_inscripcion}, this.value)"
          />
        </td>
        <td><span id="estadoBadge-${ins.id_inscripcion}" class="${badgeClass}">${estadoCalc}</span></td>
        <td>
          <button type="button" class="btn btn-accent btn-sm" onclick="guardarNotaFila(${ins.id_inscripcion})">Guardar</button>
        </td>
      </tr>
    `;
  }).join("");
}

window.previewEstadoFila = (idInscripcion, valorStr) => {
  const badge = el(`estadoBadge-${idInscripcion}`);
  if (!badge) return;
  const num = Number(valorStr);
  if (valorStr === "" || Number.isNaN(num)) {
    badge.textContent = "PENDIENTE";
    badge.className = "pill";
    return;
  }
  const estado = calcularEstadoPorNota(num);
  badge.textContent = estado;
  badge.className = estado === "APROBADO" ? "pill estado-aprobado" : "pill estado-reprobado";
};

window.guardarNotaFila = async (idInscripcion) => {
  const input = el(`notaInput-${idInscripcion}`);
  if (!input) return;
  const nota = Number(input.value);
  if (Number.isNaN(nota) || nota < 1 || nota > 5) {
    showBanner("La nota debe estar entre 1.0 y 5.0.", true);
    return;
  }
  const estadoAuto = calcularEstadoPorNota(nota);
  try {
    await apiFetch(`/notas/${idInscripcion}`, {
      method: "PUT",
      body: JSON.stringify({
        nota_final: nota,
        estado: estadoAuto,
      }),
    });
    await Promise.all([cargarInscripciones(), cargarNotas()]);
    showBanner(`Nota ${nota.toFixed(1)} guardada (${estadoAuto}) en inscripción #${idInscripcion}.`);
  } catch (err) {
    showBanner(err.message, true);
  }
};

el("guardarTodasNotasBtn")?.addEventListener("click", async () => {
  const inputs = Array.from(document.querySelectorAll("#docenteEstudiantesNotasBody .nota-input"));
  const pendientes = [];
  for (const inp of inputs) {
    if (inp.value === "") continue;
    const nota = Number(inp.value);
    if (Number.isNaN(nota) || nota < 1 || nota > 5) {
      showBanner("Revisa que todas las notas ingresadas estén entre 1.0 y 5.0.", true);
      return;
    }
    const idIns = Number(inp.id.replace("notaInput-", ""));
    pendientes.push({ idIns, nota, estado: calcularEstadoPorNota(nota) });
  }

  if (!pendientes.length) {
    showBanner("Escribe al menos una nota entre 1.0 y 5.0 para guardar.", true);
    return;
  }

  try {
    for (const item of pendientes) {
      await apiFetch(`/notas/${item.idIns}`, {
        method: "PUT",
        body: JSON.stringify({
          nota_final: item.nota,
          estado: item.estado,
        }),
      });
    }
    await Promise.all([cargarInscripciones(), cargarNotas()]);
    showBanner(`Se guardaron ${pendientes.length} calificación(es) correctamente.`);
  } catch (err) {
    showBanner(err.message, true);
  }
});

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
        semestre_actual: p.semestre_actual ?? 1,
      };
    });
    applyRoleVisibility();
  } catch {
  }
}

async function cargarMaterias() {
  try {
    const allMaterias = await apiFetch("/materias");
    state.materias = allMaterias;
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
      const grupos = state.grupos.length ? state.grupos : await apiFetch("/grupos").catch(() => []);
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
        const inscripciones = state.inscripciones.length
          ? state.inscripciones
          : await apiFetch("/inscripciones").catch(() => []);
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
        <td><span class="pill">Sem. ${inferSemestre(m)}</span></td>
        <td><span class="pill">${m.codigo_materia}</span></td>
        <td>${m.nombre}</td>
        <td>${m.creditos}</td>
        <td>${isAdmin ? `<button class="btn btn-danger" onclick="eliminarMateria(${m.id_materia})">Eliminar</button>` : "-"}</td>
      </tr>
    `).join("") || `<tr><td colspan="6">${emptyMsg}</td></tr>`;
    renderPlanEstudiosEstudiante();
    renderDocenteNotasWorkspace();
  } catch {
    el("materiasBody").innerHTML = `<tr><td colspan="6">Sin materias disponibles</td></tr>`;
  }
}

async function cargarGrupos() {
  try {
    const allGrupos = await apiFetch("/grupos");
    state.grupos = allGrupos;
    let rows = allGrupos;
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
        const inscripciones = state.inscripciones.length
          ? state.inscripciones
          : await apiFetch("/inscripciones").catch(() => []);
        inscripciones
          .filter((ins) => Number(ins.id_estudiante) === userId)
          .forEach((ins) => allowedGroupIds.add(Number(ins.id_grupo)));
        if (!isDocente) {
          emptyMsg = "No tienes grupos matriculados";
        }
      }

      rows = rows.filter((g) => allowedGroupIds.has(Number(g.id_grupo)));
    }

    el("gruposBody").innerHTML = rows.map((g) => {
      const semMat = inferSemestre(state.materiasById[Number(g.id_materia)]);
      return `
        <tr>
          <td><strong>#${g.id_grupo}</strong></td>
          <td><span class="pill">Sem. ${semMat}</span></td>
          <td>${formatMateriaLabel(g.id_materia)}</td>
          <td><span class="pill">${g.codigo_grupo}</span></td>
          <td>${formatUsuarioLabel(g.id_docente)}</td>
          <td>#${g.id_periodo}</td>
          <td>${g.cupo_maximo}</td>
          <td>${g.horario_texto}</td>
          <td>${isAdmin ? `<button class="btn btn-danger" onclick="eliminarGrupo(${g.id_grupo})">Eliminar</button>` : "-"}</td>
        </tr>
      `;
    }).join("") || `<tr><td colspan="9">${emptyMsg}</td></tr>`;
    renderPlanEstudiosEstudiante();
    renderDocenteNotasWorkspace();
  } catch {
    el("gruposBody").innerHTML = `<tr><td colspan="9">No se pudieron cargar los grupos</td></tr>`;
  }
}

async function cargarInscripciones() {
  try {
    const allRows = await apiFetch("/inscripciones");
    state.inscripciones = allRows;

    let rows = allRows;
    if (isOnlyDocente()) {
      const userId = Number(state.usuario?.id_usuario);
      const misGruposIds = new Set(
        state.grupos
          .filter((g) => Number(g.id_docente) === userId)
          .map((g) => Number(g.id_grupo))
      );
      rows = allRows.filter((i) => misGruposIds.has(Number(i.id_grupo)));
    }

    el("inscripcionesBody").innerHTML = rows.map((i) => `
      <tr>
        <td><strong>#${i.id_inscripcion}</strong></td>
        <td>${formatUsuarioLabel(i.id_estudiante)}</td>
        <td><span class="pill">${getSemestreUsuarioLabel(i.id_estudiante)}</span></td>
        <td>${formatGrupoCorto(i.id_grupo)}</td>
        <td><span class="pill">${i.estado}</span></td>
        <td>${i.nota_final ?? "-"}</td>
      </tr>
    `).join("") || `<tr><td colspan="6">${isOnlyDocente() ? "No hay estudiantes inscritos en tus materias asignadas" : "Sin inscripciones registradas"}</td></tr>`;
    renderPlanEstudiosEstudiante();
    renderDocenteNotasWorkspace();
  } catch {
    el("inscripcionesBody").innerHTML = `<tr><td colspan="6">Sin inscripciones disponibles</td></tr>`;
  }
}

async function cargarNotas() {
  try {
    const rows = await apiFetch("/notas");
    el("notasBody").innerHTML = rows.map((n) => `
      <tr>
        <td><strong>#${n.id_inscripcion}</strong></td>
        <td>${formatUsuarioLabel(n.id_estudiante)}</td>
        <td><span class="pill">${getSemestreUsuarioLabel(n.id_estudiante)}</span></td>
        <td>#${n.id_grupo}</td>
        <td><strong>${n.nota_final ?? "-"}</strong></td>
        <td><span class="pill">${n.estado}</span></td>
      </tr>
    `).join("") || `<tr><td colspan="6">Sin calificaciones registradas</td></tr>`;
  } catch {
    el("notasBody").innerHTML = `<tr><td colspan="6">Sin calificaciones disponibles</td></tr>`;
  }
}

async function cargarFacturas() {
  try {
    const rows = await apiFetch("/facturas");
    el("facturasBody").innerHTML = rows.map((f) => `
      <tr>
        <td><strong>#${f.id_factura}</strong></td>
        <td>${formatUsuarioLabel(f.id_estudiante)}</td>
        <td><span class="pill">${getSemestreUsuarioLabel(f.id_estudiante)}</span></td>
        <td>#${f.id_periodo}</td>
        <td>$${Number(f.monto).toLocaleString("es-CO")}</td>
        <td><span class="pill">${f.estado}</span></td>
        <td>${f.soporte_pago_ref || "-"}</td>
        <td>${f.fecha_vencimiento}</td>
      </tr>
    `).join("") || `<tr><td colspan="8">Sin facturas registradas para este usuario</td></tr>`;
  } catch {
    el("facturasBody").innerHTML = `<tr><td colspan="8">Sin facturas disponibles</td></tr>`;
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
        semestre_actual: u.semestre_actual ?? 1,
      };
    });

    el("usuariosBody").innerHTML = rows.map((u) => `
      <tr>
        <td><strong>#${u.id_usuario}</strong></td>
        <td>${u.codigo_institucional}</td>
        <td>${u.nombre_completo}</td>
        <td><span class="pill">Sem. ${u.semestre_actual ?? 1}</span></td>
        <td>${u.correo}</td>
        <td>${(u.roles || []).map((r) => `<span class="pill">${r}</span>`).join(" ") || "-"}</td>
        <td>${u.activo ? "Sí" : "No"}</td>
      </tr>
    `).join("") || `<tr><td colspan="7">Sin usuarios registrados</td></tr>`;
  } catch {
    el("usuariosBody").innerHTML = `<tr><td colspan="7">Sin usuarios disponibles</td></tr>`;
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
  await cargarMaterias();
  await cargarGrupos();
  await cargarInscripciones();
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
    if (el("matSemestre")) el("matSemestre").value = 1;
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
  const idGrupo = Number(el("insGrupoId").value);
  const roles = getRoles();
  const isEstudianteSolo = roles.has("ESTUDIANTE") && !roles.has("ADMINISTRATIVO");

  if (isEstudianteSolo) {
    const grupo = state.grupos.find((g) => Number(g.id_grupo) === idGrupo);
    const mat = grupo ? state.materiasById[Number(grupo.id_materia)] : null;
    const semMat = inferSemestre(mat);
    const semEst = getStudentSemestre();
    if (semMat !== semEst) {
      showBanner(`Solo puedes matricular asignaturas de tu semestre actual (Semestre ${semEst}).`, true);
      return;
    }
  }

  try {
    await apiFetch("/inscripciones", {
      method: "POST",
      body: JSON.stringify({
        id_estudiante: Number(el("insEstudianteId").value),
        id_grupo: idGrupo,
        estado: el("insEstado").value.trim() || "INSCRITA",
      }),
    });
    await Promise.all([cargarInscripciones(), cargarMaterias(), cargarGrupos()]);
    showBanner(isEstudianteSolo ? "Matrícula registrada." : `Inscripción registrada.`);
  } catch (err) {
    showBanner(err.message, true);
  }
});

el("generarFacturaBtn")?.addEventListener("click", async () => {
  const semActual = getStudentSemestre();
  const userId = Number(state.usuario?.id_usuario);
  const grupoById = new Map(state.grupos.map((g) => [Number(g.id_grupo), g]));
  const misInsc = state.inscripciones.filter((i) => Number(i.id_estudiante) === userId);
  let creditos = 0;
  misInsc.forEach((ins) => {
    const g = grupoById.get(Number(ins.id_grupo));
    const mat = g ? state.materiasById[Number(g.id_materia)] : null;
    if (mat) creditos += Number(mat.creditos || 0);
  });
  if (creditos <= 0) {
    creditos = state.materias
      .filter((m) => inferSemestre(m) === semActual)
      .reduce((acc, m) => acc + Number(m.creditos || 0), 0) || 15;
  }

  try {
    const res = await apiFetch("/facturas/generar-matricula", {
      method: "POST",
      body: JSON.stringify({
        id_estudiante: userId,
        valor_credito: VALOR_CREDITO_ESTIMADO,
      }),
    });
    await cargarFacturas();
    descargarFacturaPdf(res.factura, res.creditos_calculados || creditos, res.semestre_estudiante || semActual);
    const montoFmt = Number(res.factura?.monto || 0).toLocaleString("es-CO");
    showBanner(`Factura #${res.factura?.id_factura} generada por $${montoFmt} y descargada en PDF.`);
  } catch (err) {
    descargarFacturaPdf(null, creditos, semActual);
    showBanner(`PDF de factura descargado (aviso: ${err.message})`, true);
  }
});

el("notaForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const idIns = Number(el("notaInscripcionId").value);
  const notaVal = Number(el("notaValor").value);
  const estadoVal = el("notaEstado").value.trim() || calcularEstadoPorNota(notaVal);
  try {
    await apiFetch(`/notas/${idIns}`, {
      method: "PUT",
      body: JSON.stringify({
        nota_final: notaVal,
        estado: estadoVal,
      }),
    });
    e.target.reset();
    await Promise.all([cargarNotas(), cargarInscripciones()]);
    showBanner(`Nota actualizada en inscripción #${idIns} (${estadoVal}).`);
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
el("refreshDocenteNotasBtn")?.addEventListener("click", async () => {
  await Promise.all([cargarGrupos(), cargarInscripciones()]);
  renderDocenteNotasWorkspace();
});

renderSession();
