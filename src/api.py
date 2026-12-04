from datetime import date
from typing import Any

from fastapi import Depends, FastAPI, HTTPException, Request, status
from fastapi.middleware.cors import CORSMiddleware
from psycopg.rows import dict_row
from pydantic import BaseModel, EmailStr, Field

from src.auth import AuthenticationError, authenticate_user
from src.db import get_db_connection
from src.jwt_utils import create_access_token, get_current_user
from src.rbac import PermissionDeniedError
from src.security import hash_password

app = FastAPI(
    title="API Gestión Universitaria",
    version="0.6.0",
    description="Backend con PostgreSQL, JWT, RBAC y auditoría.",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class LoginRequest(BaseModel):
    correo: EmailStr
    password: str
    cliente_origen: str = "WEB"


class MateriaCreate(BaseModel):
    codigo_materia: str = Field(..., min_length=2, max_length=30)
    nombre: str = Field(..., min_length=2, max_length=150)
    creditos: int = Field(..., ge=1, le=20)
    descripcion: str | None = None


class MateriaUpdate(BaseModel):
    codigo_materia: str | None = Field(default=None, min_length=2, max_length=30)
    nombre: str | None = Field(default=None, min_length=2, max_length=150)
    creditos: int | None = Field(default=None, ge=1, le=20)
    descripcion: str | None = None


class GrupoCreate(BaseModel):
    id_materia: int = Field(..., ge=1)
    id_periodo: int = Field(..., ge=1)
    id_docente: int = Field(..., ge=1)
    codigo_grupo: str = Field(..., min_length=1, max_length=30)
    cupo_maximo: int = Field(..., ge=1, le=500)
    horario_texto: str = Field(..., min_length=2, max_length=200)


class GrupoUpdate(BaseModel):
    id_materia: int | None = Field(default=None, ge=1)
    id_periodo: int | None = Field(default=None, ge=1)
    id_docente: int | None = Field(default=None, ge=1)
    codigo_grupo: str | None = Field(default=None, min_length=1, max_length=30)
    cupo_maximo: int | None = Field(default=None, ge=1, le=500)
    horario_texto: str | None = Field(default=None, min_length=2, max_length=200)


class InscripcionCreate(BaseModel):
    id_estudiante: int = Field(..., ge=1)
    id_grupo: int = Field(..., ge=1)
    estado: str = Field(default="INSCRITO", min_length=2, max_length=30)
    nota_final: float | None = Field(default=None, ge=0.0, le=5.0)


class InscripcionUpdate(BaseModel):
    estado: str | None = Field(default=None, min_length=2, max_length=30)
    nota_final: float | None = Field(default=None, ge=0.0, le=5.0)


class NotaCreate(BaseModel):
    id_estudiante: int = Field(..., ge=1)
    id_grupo: int = Field(..., ge=1)
    nota_final: float | None = Field(default=None, ge=0.0, le=5.0)
    estado: str | None = Field(default=None, min_length=2, max_length=30)


class NotaUpdate(BaseModel):
    nota_final: float | None = Field(default=None, ge=0.0, le=5.0)
    estado: str | None = Field(default=None, min_length=2, max_length=30)


class FacturaCreate(BaseModel):
    id_estudiante: int = Field(..., ge=1)
    id_periodo: int = Field(..., ge=1)
    monto: float = Field(..., gt=0)
    estado: str = Field(default="PENDIENTE", min_length=2, max_length=30)
    soporte_pago_ref: str | None = Field(default=None, max_length=150)
    fecha_vencimiento: date


class FacturaUpdate(BaseModel):
    monto: float | None = Field(default=None, gt=0)
    estado: str | None = Field(default=None, min_length=2, max_length=30)
    soporte_pago_ref: str | None = Field(default=None, max_length=150)
    fecha_vencimiento: date | None = None




class UsuarioCreate(BaseModel):
    codigo_institucional: str = Field(..., min_length=2, max_length=50)
    correo: EmailStr
    nombre_completo: str = Field(..., min_length=2, max_length=150)
    password: str = Field(..., min_length=8, max_length=128)
    roles: list[str] = Field(..., min_length=1)
    telefono: str | None = Field(default=None, max_length=40)
    direccion: str | None = Field(default=None, max_length=200)
    contacto_emergencia: str | None = Field(default=None, max_length=150)
    activo: bool = True


class UsuarioPasswordUpdate(BaseModel):
    password: str = Field(..., min_length=8, max_length=128)


class UsuarioRolesUpdate(BaseModel):
    roles: list[str] = Field(..., min_length=1)

def _get_client_ip(request: Request) -> str:
    return request.client.host if request.client else "127.0.0.1"


def _audit_log(
    id_usuario: int | None,
    accion: str,
    recurso_afectado: str,
    ip_origen: str,
    resultado: str,
    cliente_origen: str = "WEB",
) -> None:
    try:
        with get_db_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO logs_auditoria (
                        id_usuario,
                        accion,
                        recurso_afectado,
                        ip_origen,
                        cliente_origen,
                        resultado
                    )
                    VALUES (%s, %s, %s, %s, %s, %s)
                    """,
                    (
                        id_usuario,
                        accion,
                        recurso_afectado,
                        ip_origen,
                        cliente_origen,
                        resultado,
                    ),
                )
            conn.commit()
    except Exception:
        pass


def _check_roles_or_audit(
    user: dict[str, Any],
    allowed_roles: set[str],
    accion: str,
    recurso: str,
    ip_origen: str,
) -> None:
    user_roles = set(user.get("roles", []))
    if not (user_roles & allowed_roles):
        _audit_log(
            id_usuario=user.get("id_usuario"),
            accion=accion,
            recurso_afectado=recurso,
            ip_origen=ip_origen,
            resultado="DENEGADO",
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Acceso denegado. Se requiere uno de los roles: {sorted(allowed_roles)}.",
        )


def _calcular_estado_nota(nota_final: float | None, estado_enviado: str | None) -> str:
    if estado_enviado is not None:
        return estado_enviado.strip().upper()
    if nota_final is None:
        return "INSCRITO"
    return "APROBADO" if nota_final >= 3.0 else "REPROBADO"


@app.get("/health")
def health_check():
    return {"status": "ok", "servicio": "gestion_universitaria_api"}


@app.post("/auth/login")
def login(payload: LoginRequest):
    try:
        user_info = authenticate_user(
            correo=payload.correo,
            password_plana=payload.password,
            cliente_origen=payload.cliente_origen,
        )
        token = create_access_token(user_info)
        return {
            "access_token": token,
            "token_type": "bearer",
            "usuario": user_info,
        }
    except AuthenticationError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(exc),
        ) from exc
    except PermissionDeniedError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=str(exc),
        ) from exc


# --- CRUD MATERIAS ---

@app.get("/materias")
def listar_materias(
    request: Request,
    current_user: dict[str, Any] = Depends(get_current_user),
):
    ip = _get_client_ip(request)
    _check_roles_or_audit(
        user=current_user,
        allowed_roles={"ESTUDIANTE", "DOCENTE", "ADMINISTRATIVO"},
        accion="LISTAR_MATERIAS",
        recurso="materias",
        ip_origen=ip,
    )
    with get_db_connection() as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute(
                """
                SELECT id_materia, codigo_materia, nombre, creditos, descripcion
                FROM materias
                ORDER BY id_materia ASC
                """
            )
            materias = cur.fetchall()

    _audit_log(
        id_usuario=current_user.get("id_usuario"),
        accion="LISTAR_MATERIAS",
        recurso_afectado="materias",
        ip_origen=ip,
        resultado="EXITO",
    )
    return materias


@app.get("/materias/{id_materia}")
def obtener_materia(
    id_materia: int,
    request: Request,
    current_user: dict[str, Any] = Depends(get_current_user),
):
    ip = _get_client_ip(request)
    _check_roles_or_audit(
        user=current_user,
        allowed_roles={"ESTUDIANTE", "DOCENTE", "ADMINISTRATIVO"},
        accion="CONSULTAR_MATERIA",
        recurso=f"materias:{id_materia}",
        ip_origen=ip,
    )
    with get_db_connection() as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute(
                """
                SELECT id_materia, codigo_materia, nombre, creditos, descripcion
                FROM materias
                WHERE id_materia = %s
                """,
                (id_materia,),
            )
            materia = cur.fetchone()

    if not materia:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Materia no encontrada.",
        )

    _audit_log(
        id_usuario=current_user.get("id_usuario"),
        accion="CONSULTAR_MATERIA",
        recurso_afectado=f"materias:{id_materia}",
        ip_origen=ip,
        resultado="EXITO",
    )
    return materia


@app.post("/materias", status_code=status.HTTP_201_CREATED)
def crear_materia(
    payload: MateriaCreate,
    request: Request,
    current_user: dict[str, Any] = Depends(get_current_user),
):
    ip = _get_client_ip(request)
    _check_roles_or_audit(
        user=current_user,
        allowed_roles={"ADMINISTRATIVO"},
        accion="CREAR_MATERIA",
        recurso="materias",
        ip_origen=ip,
    )
    try:
        with get_db_connection() as conn:
            with conn.cursor(row_factory=dict_row) as cur:
                cur.execute(
                    """
                    INSERT INTO materias (codigo_materia, nombre, creditos, descripcion)
                    VALUES (%s, %s, %s, %s)
                    RETURNING id_materia, codigo_materia, nombre, creditos, descripcion
                    """,
                    (
                        payload.codigo_materia.strip(),
                        payload.nombre.strip(),
                        payload.creditos,
                        payload.descripcion,
                    ),
                )
                creada = cur.fetchone()
            conn.commit()
    except Exception as exc:
        _audit_log(
            id_usuario=current_user.get("id_usuario"),
            accion="CREAR_MATERIA",
            recurso_afectado="materias",
            ip_origen=ip,
            resultado="ERROR",
        )
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"No se pudo crear la materia: {exc}",
        ) from exc

    _audit_log(
        id_usuario=current_user.get("id_usuario"),
        accion="CREAR_MATERIA",
        recurso_afectado=f"materias:{creada['id_materia']}",
        ip_origen=ip,
        resultado="EXITO",
    )
    return creada


@app.put("/materias/{id_materia}")
def actualizar_materia(
    id_materia: int,
    payload: MateriaUpdate,
    request: Request,
    current_user: dict[str, Any] = Depends(get_current_user),
):
    ip = _get_client_ip(request)
    _check_roles_or_audit(
        user=current_user,
        allowed_roles={"ADMINISTRATIVO"},
        accion="ACTUALIZAR_MATERIA",
        recurso=f"materias:{id_materia}",
        ip_origen=ip,
    )
    campos = []
    valores = []
    if payload.codigo_materia is not None:
        campos.append("codigo_materia = %s")
        valores.append(payload.codigo_materia.strip())
    if payload.nombre is not None:
        campos.append("nombre = %s")
        valores.append(payload.nombre.strip())
    if payload.creditos is not None:
        campos.append("creditos = %s")
        valores.append(payload.creditos)
    if payload.descripcion is not None:
        campos.append("descripcion = %s")
        valores.append(payload.descripcion)

    if not campos:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Envía al menos un campo para actualizar.",
        )

    valores.append(id_materia)
    try:
        with get_db_connection() as conn:
            with conn.cursor(row_factory=dict_row) as cur:
                cur.execute(
                    f"""
                    UPDATE materias
                    SET {", ".join(campos)}
                    WHERE id_materia = %s
                    RETURNING id_materia, codigo_materia, nombre, creditos, descripcion
                    """,
                    valores,
                )
                actualizada = cur.fetchone()
            conn.commit()
    except Exception as exc:
        _audit_log(
            id_usuario=current_user.get("id_usuario"),
            accion="ACTUALIZAR_MATERIA",
            recurso_afectado=f"materias:{id_materia}",
            ip_origen=ip,
            resultado="ERROR",
        )
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"No se pudo actualizar la materia: {exc}",
        ) from exc

    if not actualizada:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Materia no encontrada.",
        )

    _audit_log(
        id_usuario=current_user.get("id_usuario"),
        accion="ACTUALIZAR_MATERIA",
        recurso_afectado=f"materias:{id_materia}",
        ip_origen=ip,
        resultado="EXITO",
    )
    return actualizada


@app.delete("/materias/{id_materia}")
def eliminar_materia(
    id_materia: int,
    request: Request,
    current_user: dict[str, Any] = Depends(get_current_user),
):
    ip = _get_client_ip(request)
    _check_roles_or_audit(
        user=current_user,
        allowed_roles={"ADMINISTRATIVO"},
        accion="ELIMINAR_MATERIA",
        recurso=f"materias:{id_materia}",
        ip_origen=ip,
    )
    try:
        with get_db_connection() as conn:
            with conn.cursor(row_factory=dict_row) as cur:
                cur.execute(
                    """
                    DELETE FROM materias
                    WHERE id_materia = %s
                    RETURNING id_materia
                    """,
                    (id_materia,),
                )
                eliminada = cur.fetchone()
            conn.commit()
    except Exception as exc:
        _audit_log(
            id_usuario=current_user.get("id_usuario"),
            accion="ELIMINAR_MATERIA",
            recurso_afectado=f"materias:{id_materia}",
            ip_origen=ip,
            resultado="ERROR",
        )
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"No se pudo eliminar la materia: {exc}",
        ) from exc

    if not eliminada:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Materia no encontrada.",
        )

    _audit_log(
        id_usuario=current_user.get("id_usuario"),
        accion="ELIMINAR_MATERIA",
        recurso_afectado=f"materias:{id_materia}",
        ip_origen=ip,
        resultado="EXITO",
    )
    return {"mensaje": "Materia eliminada correctamente.", "id_materia": id_materia}


# --- CRUD GRUPOS ---

@app.get("/grupos")
def listar_grupos(
    request: Request,
    current_user: dict[str, Any] = Depends(get_current_user),
):
    ip = _get_client_ip(request)
    _check_roles_or_audit(
        user=current_user,
        allowed_roles={"ESTUDIANTE", "DOCENTE", "ADMINISTRATIVO"},
        accion="LISTAR_GRUPOS",
        recurso="grupos",
        ip_origen=ip,
    )
    with get_db_connection() as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute(
                """
                SELECT
                    id_grupo,
                    id_materia,
                    id_periodo,
                    id_docente,
                    codigo_grupo,
                    cupo_maximo,
                    horario_texto
                FROM grupos
                ORDER BY id_grupo ASC
                """
            )
            grupos = cur.fetchall()

    _audit_log(
        id_usuario=current_user.get("id_usuario"),
        accion="LISTAR_GRUPOS",
        recurso_afectado="grupos",
        ip_origen=ip,
        resultado="EXITO",
    )
    return grupos


@app.get("/grupos/{id_grupo}")
def obtener_grupo(
    id_grupo: int,
    request: Request,
    current_user: dict[str, Any] = Depends(get_current_user),
):
    ip = _get_client_ip(request)
    _check_roles_or_audit(
        user=current_user,
        allowed_roles={"ESTUDIANTE", "DOCENTE", "ADMINISTRATIVO"},
        accion="CONSULTAR_GRUPO",
        recurso=f"grupos:{id_grupo}",
        ip_origen=ip,
    )
    with get_db_connection() as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute(
                """
                SELECT
                    id_grupo,
                    id_materia,
                    id_periodo,
                    id_docente,
                    codigo_grupo,
                    cupo_maximo,
                    horario_texto
                FROM grupos
                WHERE id_grupo = %s
                """,
                (id_grupo,),
            )
            grupo = cur.fetchone()

    if not grupo:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Grupo no encontrado.",
        )

    _audit_log(
        id_usuario=current_user.get("id_usuario"),
        accion="CONSULTAR_GRUPO",
        recurso_afectado=f"grupos:{id_grupo}",
        ip_origen=ip,
        resultado="EXITO",
    )
    return grupo


@app.post("/grupos", status_code=status.HTTP_201_CREATED)
def crear_grupo(
    payload: GrupoCreate,
    request: Request,
    current_user: dict[str, Any] = Depends(get_current_user),
):
    ip = _get_client_ip(request)
    _check_roles_or_audit(
        user=current_user,
        allowed_roles={"ADMINISTRATIVO"},
        accion="CREAR_GRUPO",
        recurso="grupos",
        ip_origen=ip,
    )
    try:
        with get_db_connection() as conn:
            with conn.cursor(row_factory=dict_row) as cur:
                cur.execute(
                    """
                    INSERT INTO grupos (
                        id_materia,
                        id_periodo,
                        id_docente,
                        codigo_grupo,
                        cupo_maximo,
                        horario_texto
                    )
                    VALUES (%s, %s, %s, %s, %s, %s)
                    RETURNING
                        id_grupo,
                        id_materia,
                        id_periodo,
                        id_docente,
                        codigo_grupo,
                        cupo_maximo,
                        horario_texto
                    """,
                    (
                        payload.id_materia,
                        payload.id_periodo,
                        payload.id_docente,
                        payload.codigo_grupo.strip(),
                        payload.cupo_maximo,
                        payload.horario_texto.strip(),
                    ),
                )
                creado = cur.fetchone()
            conn.commit()
    except Exception as exc:
        _audit_log(
            id_usuario=current_user.get("id_usuario"),
            accion="CREAR_GRUPO",
            recurso_afectado="grupos",
            ip_origen=ip,
            resultado="ERROR",
        )
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"No se pudo crear el grupo: {exc}",
        ) from exc

    _audit_log(
        id_usuario=current_user.get("id_usuario"),
        accion="CREAR_GRUPO",
        recurso_afectado=f"grupos:{creado['id_grupo']}",
        ip_origen=ip,
        resultado="EXITO",
    )
    return creado


@app.put("/grupos/{id_grupo}")
def actualizar_grupo(
    id_grupo: int,
    payload: GrupoUpdate,
    request: Request,
    current_user: dict[str, Any] = Depends(get_current_user),
):
    ip = _get_client_ip(request)
    _check_roles_or_audit(
        user=current_user,
        allowed_roles={"ADMINISTRATIVO"},
        accion="ACTUALIZAR_GRUPO",
        recurso=f"grupos:{id_grupo}",
        ip_origen=ip,
    )
    campos = []
    valores = []
    if payload.id_materia is not None:
        campos.append("id_materia = %s")
        valores.append(payload.id_materia)
    if payload.id_periodo is not None:
        campos.append("id_periodo = %s")
        valores.append(payload.id_periodo)
    if payload.id_docente is not None:
        campos.append("id_docente = %s")
        valores.append(payload.id_docente)
    if payload.codigo_grupo is not None:
        campos.append("codigo_grupo = %s")
        valores.append(payload.codigo_grupo.strip())
    if payload.cupo_maximo is not None:
        campos.append("cupo_maximo = %s")
        valores.append(payload.cupo_maximo)
    if payload.horario_texto is not None:
        campos.append("horario_texto = %s")
        valores.append(payload.horario_texto.strip())

    if not campos:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Envía al menos un campo para actualizar.",
        )

    valores.append(id_grupo)
    try:
        with get_db_connection() as conn:
            with conn.cursor(row_factory=dict_row) as cur:
                cur.execute(
                    f"""
                    UPDATE grupos
                    SET {", ".join(campos)}
                    WHERE id_grupo = %s
                    RETURNING
                        id_grupo,
                        id_materia,
                        id_periodo,
                        id_docente,
                        codigo_grupo,
                        cupo_maximo,
                        horario_texto
                    """,
                    valores,
                )
                actualizado = cur.fetchone()
            conn.commit()
    except Exception as exc:
        _audit_log(
            id_usuario=current_user.get("id_usuario"),
            accion="ACTUALIZAR_GRUPO",
            recurso_afectado=f"grupos:{id_grupo}",
            ip_origen=ip,
            resultado="ERROR",
        )
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"No se pudo actualizar el grupo: {exc}",
        ) from exc

    if not actualizado:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Grupo no encontrado.",
        )

    _audit_log(
        id_usuario=current_user.get("id_usuario"),
        accion="ACTUALIZAR_GRUPO",
        recurso_afectado=f"grupos:{id_grupo}",
        ip_origen=ip,
        resultado="EXITO",
    )
    return actualizado


@app.delete("/grupos/{id_grupo}")
def eliminar_grupo(
    id_grupo: int,
    request: Request,
    current_user: dict[str, Any] = Depends(get_current_user),
):
    ip = _get_client_ip(request)
    _check_roles_or_audit(
        user=current_user,
        allowed_roles={"ADMINISTRATIVO"},
        accion="ELIMINAR_GRUPO",
        recurso=f"grupos:{id_grupo}",
        ip_origen=ip,
    )
    try:
        with get_db_connection() as conn:
            with conn.cursor(row_factory=dict_row) as cur:
                cur.execute(
                    """
                    DELETE FROM grupos
                    WHERE id_grupo = %s
                    RETURNING id_grupo
                    """,
                    (id_grupo,),
                )
                eliminado = cur.fetchone()
            conn.commit()
    except Exception as exc:
        _audit_log(
            id_usuario=current_user.get("id_usuario"),
            accion="ELIMINAR_GRUPO",
            recurso_afectado=f"grupos:{id_grupo}",
            ip_origen=ip,
            resultado="ERROR",
        )
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"No se pudo eliminar el grupo: {exc}",
        ) from exc

    if not eliminado:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Grupo no encontrado.",
        )

    _audit_log(
        id_usuario=current_user.get("id_usuario"),
        accion="ELIMINAR_GRUPO",
        recurso_afectado=f"grupos:{id_grupo}",
        ip_origen=ip,
        resultado="EXITO",
    )
    return {"mensaje": "Grupo eliminado correctamente.", "id_grupo": id_grupo}


# --- CRUD INSCRIPCIONES ---

@app.get("/inscripciones")
def listar_inscripciones(
    request: Request,
    current_user: dict[str, Any] = Depends(get_current_user),
):
    ip = _get_client_ip(request)
    _check_roles_or_audit(
        user=current_user,
        allowed_roles={"ESTUDIANTE", "DOCENTE", "ADMINISTRATIVO"},
        accion="LISTAR_INSCRIPCIONES",
        recurso="inscripciones",
        ip_origen=ip,
    )
    roles = set(current_user.get("roles", []))
    es_staff = bool(roles & {"ADMINISTRATIVO", "DOCENTE"})

    with get_db_connection() as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            if es_staff:
                cur.execute(
                    """
                    SELECT
                        id_inscripcion,
                        id_estudiante,
                        id_grupo,
                        estado,
                        nota_final,
                        fecha_registro
                    FROM inscripciones
                    ORDER BY id_inscripcion ASC
                    """
                )
            else:
                cur.execute(
                    """
                    SELECT
                        id_inscripcion,
                        id_estudiante,
                        id_grupo,
                        estado,
                        nota_final,
                        fecha_registro
                    FROM inscripciones
                    WHERE id_estudiante = %s
                    ORDER BY id_inscripcion ASC
                    """,
                    (current_user.get("id_usuario"),),
                )
            inscripciones = cur.fetchall()

    _audit_log(
        id_usuario=current_user.get("id_usuario"),
        accion="LISTAR_INSCRIPCIONES",
        recurso_afectado="inscripciones",
        ip_origen=ip,
        resultado="EXITO",
    )
    return inscripciones


@app.get("/inscripciones/{id_inscripcion}")
def obtener_inscripcion(
    id_inscripcion: int,
    request: Request,
    current_user: dict[str, Any] = Depends(get_current_user),
):
    ip = _get_client_ip(request)
    _check_roles_or_audit(
        user=current_user,
        allowed_roles={"ESTUDIANTE", "DOCENTE", "ADMINISTRATIVO"},
        accion="CONSULTAR_INSCRIPCION",
        recurso=f"inscripciones:{id_inscripcion}",
        ip_origen=ip,
    )
    with get_db_connection() as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute(
                """
                SELECT
                    id_inscripcion,
                    id_estudiante,
                    id_grupo,
                    estado,
                    nota_final,
                    fecha_registro
                FROM inscripciones
                WHERE id_inscripcion = %s
                """,
                (id_inscripcion,),
            )
            inscripcion = cur.fetchone()

    if not inscripcion:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Inscripción no encontrada.",
        )

    roles = set(current_user.get("roles", []))
    es_staff = bool(roles & {"ADMINISTRATIVO", "DOCENTE"})
    if not es_staff and inscripcion["id_estudiante"] != current_user.get("id_usuario"):
        _audit_log(
            id_usuario=current_user.get("id_usuario"),
            accion="CONSULTAR_INSCRIPCION",
            recurso_afectado=f"inscripciones:{id_inscripcion}",
            ip_origen=ip,
            resultado="DENEGADO",
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No puedes consultar inscripciones de otro estudiante.",
        )

    _audit_log(
        id_usuario=current_user.get("id_usuario"),
        accion="CONSULTAR_INSCRIPCION",
        recurso_afectado=f"inscripciones:{id_inscripcion}",
        ip_origen=ip,
        resultado="EXITO",
    )
    return inscripcion


@app.post("/inscripciones", status_code=status.HTTP_201_CREATED)
def crear_inscripcion(
    payload: InscripcionCreate,
    request: Request,
    current_user: dict[str, Any] = Depends(get_current_user),
):
    ip = _get_client_ip(request)
    _check_roles_or_audit(
        user=current_user,
        allowed_roles={"ESTUDIANTE", "ADMINISTRATIVO"},
        accion="CREAR_INSCRIPCION",
        recurso="inscripciones",
        ip_origen=ip,
    )
    roles = set(current_user.get("roles", []))
    if "ADMINISTRATIVO" not in roles and payload.id_estudiante != current_user.get("id_usuario"):
        _audit_log(
            id_usuario=current_user.get("id_usuario"),
            accion="CREAR_INSCRIPCION",
            recurso="inscripciones",
            ip_origen=ip,
            resultado="DENEGADO",
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Un estudiante solo puede inscribirse a sí mismo.",
        )

    try:
        with get_db_connection() as conn:
            with conn.cursor(row_factory=dict_row) as cur:
                cur.execute(
                    "SELECT id_grupo, cupo_maximo FROM grupos WHERE id_grupo = %s",
                    (payload.id_grupo,),
                )
                grupo = cur.fetchone()
                if not grupo:
                    raise HTTPException(
                        status_code=status.HTTP_404_NOT_FOUND,
                        detail="El grupo indicado no existe.",
                    )

                cur.execute(
                    """
                    SELECT COUNT(*) AS total
                    FROM inscripciones
                    WHERE id_grupo = %s AND UPPER(estado) <> 'CANCELADA'
                    """,
                    (payload.id_grupo,),
                )
                ocupados = cur.fetchone()["total"]
                if ocupados >= grupo["cupo_maximo"]:
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail="El grupo ya alcanzó su cupo máximo.",
                    )

                cur.execute(
                    """
                    SELECT id_inscripcion
                    FROM inscripciones
                    WHERE id_estudiante = %s AND id_grupo = %s
                    """,
                    (payload.id_estudiante, payload.id_grupo),
                )
                if cur.fetchone():
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail="El estudiante ya está inscrito en este grupo.",
                    )

                cur.execute(
                    """
                    INSERT INTO inscripciones (
                        id_estudiante,
                        id_grupo,
                        estado,
                        nota_final,
                        fecha_registro
                    )
                    VALUES (%s, %s, %s, %s, NOW())
                    RETURNING
                        id_inscripcion,
                        id_estudiante,
                        id_grupo,
                        estado,
                        nota_final,
                        fecha_registro
                    """,
                    (
                        payload.id_estudiante,
                        payload.id_grupo,
                        payload.estado.strip().upper(),
                        payload.nota_final,
                    ),
                )
                creada = cur.fetchone()
            conn.commit()
    except HTTPException:
        raise
    except Exception as exc:
        _audit_log(
            id_usuario=current_user.get("id_usuario"),
            accion="CREAR_INSCRIPCION",
            recurso_afectado="inscripciones",
            ip_origen=ip,
            resultado="ERROR",
        )
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"No se pudo crear la inscripción: {exc}",
        ) from exc

    _audit_log(
        id_usuario=current_user.get("id_usuario"),
        accion="CREAR_INSCRIPCION",
        recurso_afectado=f"inscripciones:{creada['id_inscripcion']}",
        ip_origen=ip,
        resultado="EXITO",
    )
    return creada


@app.put("/inscripciones/{id_inscripcion}")
def actualizar_inscripcion(
    id_inscripcion: int,
    payload: InscripcionUpdate,
    request: Request,
    current_user: dict[str, Any] = Depends(get_current_user),
):
    ip = _get_client_ip(request)
    _check_roles_or_audit(
        user=current_user,
        allowed_roles={"DOCENTE", "ADMINISTRATIVO"},
        accion="ACTUALIZAR_INSCRIPCION",
        recurso=f"inscripciones:{id_inscripcion}",
        ip_origen=ip,
    )
    campos = []
    valores = []
    if payload.estado is not None:
        campos.append("estado = %s")
        valores.append(payload.estado.strip().upper())
    if payload.nota_final is not None:
        campos.append("nota_final = %s")
        valores.append(payload.nota_final)

    if not campos:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Envía al menos un campo para actualizar.",
        )

    valores.append(id_inscripcion)
    try:
        with get_db_connection() as conn:
            with conn.cursor(row_factory=dict_row) as cur:
                cur.execute(
                    f"""
                    UPDATE inscripciones
                    SET {", ".join(campos)}
                    WHERE id_inscripcion = %s
                    RETURNING
                        id_inscripcion,
                        id_estudiante,
                        id_grupo,
                        estado,
                        nota_final,
                        fecha_registro
                    """,
                    valores,
                )
                actualizada = cur.fetchone()
            conn.commit()
    except Exception as exc:
        _audit_log(
            id_usuario=current_user.get("id_usuario"),
            accion="ACTUALIZAR_INSCRIPCION",
            recurso_afectado=f"inscripciones:{id_inscripcion}",
            ip_origen=ip,
            resultado="ERROR",
        )
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"No se pudo actualizar la inscripción: {exc}",
        ) from exc

    if not actualizada:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Inscripción no encontrada.",
        )

    _audit_log(
        id_usuario=current_user.get("id_usuario"),
        accion="ACTUALIZAR_INSCRIPCION",
        recurso_afectado=f"inscripciones:{id_inscripcion}",
        ip_origen=ip,
        resultado="EXITO",
    )
    return actualizada


@app.delete("/inscripciones/{id_inscripcion}")
def eliminar_inscripcion(
    id_inscripcion: int,
    request: Request,
    current_user: dict[str, Any] = Depends(get_current_user),
):
    ip = _get_client_ip(request)
    _check_roles_or_audit(
        user=current_user,
        allowed_roles={"ADMINISTRATIVO"},
        accion="ELIMINAR_INSCRIPCION",
        recurso=f"inscripciones:{id_inscripcion}",
        ip_origen=ip,
    )
    try:
        with get_db_connection() as conn:
            with conn.cursor(row_factory=dict_row) as cur:
                cur.execute(
                    """
                    DELETE FROM inscripciones
                    WHERE id_inscripcion = %s
                    RETURNING id_inscripcion
                    """,
                    (id_inscripcion,),
                )
                eliminada = cur.fetchone()
            conn.commit()
    except Exception as exc:
        _audit_log(
            id_usuario=current_user.get("id_usuario"),
            accion="ELIMINAR_INSCRIPCION",
            recurso_afectado=f"inscripciones:{id_inscripcion}",
            ip_origen=ip,
            resultado="ERROR",
        )
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"No se pudo eliminar la inscripción: {exc}",
        ) from exc

    if not eliminada:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Inscripción no encontrada.",
        )

    _audit_log(
        id_usuario=current_user.get("id_usuario"),
        accion="ELIMINAR_INSCRIPCION",
        recurso_afectado=f"inscripciones:{id_inscripcion}",
        ip_origen=ip,
        resultado="EXITO",
    )
    return {"mensaje": "Inscripción eliminada correctamente.", "id_inscripcion": id_inscripcion}


# --- CRUD NOTAS ---

@app.get("/notas")
def listar_notas(
    request: Request,
    current_user: dict[str, Any] = Depends(get_current_user),
):
    ip = _get_client_ip(request)
    _check_roles_or_audit(
        user=current_user,
        allowed_roles={"ESTUDIANTE", "DOCENTE", "ADMINISTRATIVO"},
        accion="LISTAR_NOTAS",
        recurso="notas",
        ip_origen=ip,
    )
    roles = set(current_user.get("roles", []))
    user_id = current_user.get("id_usuario")

    with get_db_connection() as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            if "ADMINISTRATIVO" in roles:
                cur.execute(
                    """
                    SELECT
                        i.id_inscripcion,
                        i.id_estudiante,
                        i.id_grupo,
                        g.id_docente,
                        i.nota_final,
                        i.estado,
                        i.fecha_registro
                    FROM inscripciones i
                    JOIN grupos g ON g.id_grupo = i.id_grupo
                    ORDER BY i.id_inscripcion ASC
                    """
                )
            elif "DOCENTE" in roles:
                cur.execute(
                    """
                    SELECT
                        i.id_inscripcion,
                        i.id_estudiante,
                        i.id_grupo,
                        g.id_docente,
                        i.nota_final,
                        i.estado,
                        i.fecha_registro
                    FROM inscripciones i
                    JOIN grupos g ON g.id_grupo = i.id_grupo
                    WHERE g.id_docente = %s
                    ORDER BY i.id_inscripcion ASC
                    """,
                    (user_id,),
                )
            else:
                cur.execute(
                    """
                    SELECT
                        i.id_inscripcion,
                        i.id_estudiante,
                        i.id_grupo,
                        g.id_docente,
                        i.nota_final,
                        i.estado,
                        i.fecha_registro
                    FROM inscripciones i
                    JOIN grupos g ON g.id_grupo = i.id_grupo
                    WHERE i.id_estudiante = %s
                    ORDER BY i.id_inscripcion ASC
                    """,
                    (user_id,),
                )
            notas = cur.fetchall()

    _audit_log(
        id_usuario=user_id,
        accion="LISTAR_NOTAS",
        recurso_afectado="notas",
        ip_origen=ip,
        resultado="EXITO",
    )
    return notas


@app.get("/notas/{id_inscripcion}")
def obtener_nota(
    id_inscripcion: int,
    request: Request,
    current_user: dict[str, Any] = Depends(get_current_user),
):
    ip = _get_client_ip(request)
    _check_roles_or_audit(
        user=current_user,
        allowed_roles={"ESTUDIANTE", "DOCENTE", "ADMINISTRATIVO"},
        accion="CONSULTAR_NOTA",
        recurso=f"notas:{id_inscripcion}",
        ip_origen=ip,
    )
    roles = set(current_user.get("roles", []))
    user_id = current_user.get("id_usuario")

    with get_db_connection() as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute(
                """
                SELECT
                    i.id_inscripcion,
                    i.id_estudiante,
                    i.id_grupo,
                    g.id_docente,
                    i.nota_final,
                    i.estado,
                    i.fecha_registro
                FROM inscripciones i
                JOIN grupos g ON g.id_grupo = i.id_grupo
                WHERE i.id_inscripcion = %s
                """,
                (id_inscripcion,),
            )
            nota = cur.fetchone()

    if not nota:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Registro de nota/inscripción no encontrado.",
        )

    es_admin = "ADMINISTRATIVO" in roles
    es_docente_grupo = ("DOCENTE" in roles) and (nota["id_docente"] == user_id)
    es_estudiante_dueno = ("ESTUDIANTE" in roles) and (nota["id_estudiante"] == user_id)

    if not (es_admin or es_docente_grupo or es_estudiante_dueno):
        _audit_log(
            id_usuario=user_id,
            accion="CONSULTAR_NOTA",
            recurso_afectado=f"notas:{id_inscripcion}",
            ip_origen=ip,
            resultado="DENEGADO",
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No tienes permiso para consultar esta calificación.",
        )

    _audit_log(
        id_usuario=user_id,
        accion="CONSULTAR_NOTA",
        recurso_afectado=f"notas:{id_inscripcion}",
        ip_origen=ip,
        resultado="EXITO",
    )
    return nota


@app.post("/notas", status_code=status.HTTP_201_CREATED)
def crear_nota(
    payload: NotaCreate,
    request: Request,
    current_user: dict[str, Any] = Depends(get_current_user),
):
    ip = _get_client_ip(request)
    _check_roles_or_audit(
        user=current_user,
        allowed_roles={"DOCENTE", "ADMINISTRATIVO"},
        accion="CREAR_NOTA",
        recurso="notas",
        ip_origen=ip,
    )
    roles = set(current_user.get("roles", []))
    user_id = current_user.get("id_usuario")
    estado_final = _calcular_estado_nota(payload.nota_final, payload.estado)

    try:
        with get_db_connection() as conn:
            with conn.cursor(row_factory=dict_row) as cur:
                cur.execute(
                    "SELECT id_grupo, id_docente, cupo_maximo FROM grupos WHERE id_grupo = %s",
                    (payload.id_grupo,),
                )
                grupo = cur.fetchone()
                if not grupo:
                    raise HTTPException(
                        status_code=status.HTTP_404_NOT_FOUND,
                        detail="El grupo indicado no existe.",
                    )

                if "ADMINISTRATIVO" not in roles and grupo["id_docente"] != user_id:
                    _audit_log(
                        id_usuario=user_id,
                        accion="CREAR_NOTA",
                        recurso="notas",
                        ip_origen=ip,
                        resultado="DENEGADO",
                    )
                    raise HTTPException(
                        status_code=status.HTTP_403_FORBIDDEN,
                        detail="Solo puedes registrar calificaciones en grupos asignados a ti.",
                    )

                cur.execute(
                    """
                    SELECT COUNT(*) AS total
                    FROM inscripciones
                    WHERE id_grupo = %s AND UPPER(estado) <> 'CANCELADA'
                    """,
                    (payload.id_grupo,),
                )
                ocupados = cur.fetchone()["total"]
                if ocupados >= grupo["cupo_maximo"]:
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail="El grupo ya alcanzó su cupo máximo.",
                    )

                cur.execute(
                    """
                    SELECT id_inscripcion
                    FROM inscripciones
                    WHERE id_estudiante = %s AND id_grupo = %s
                    """,
                    (payload.id_estudiante, payload.id_grupo),
                )
                if cur.fetchone():
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail="El estudiante ya tiene registro en este grupo; usa PUT /notas/{id_inscripcion}.",
                    )

                cur.execute(
                    """
                    INSERT INTO inscripciones (
                        id_estudiante,
                        id_grupo,
                        estado,
                        nota_final,
                        fecha_registro
                    )
                    VALUES (%s, %s, %s, %s, NOW())
                    RETURNING
                        id_inscripcion,
                        id_estudiante,
                        id_grupo,
                        nota_final,
                        estado,
                        fecha_registro
                    """,
                    (
                        payload.id_estudiante,
                        payload.id_grupo,
                        estado_final,
                        payload.nota_final,
                    ),
                )
                creada = cur.fetchone()
            conn.commit()
    except HTTPException:
        raise
    except Exception as exc:
        _audit_log(
            id_usuario=user_id,
            accion="CREAR_NOTA",
            recurso="notas",
            ip_origen=ip,
            resultado="ERROR",
        )
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"No se pudo registrar la nota: {exc}",
        ) from exc

    _audit_log(
        id_usuario=user_id,
        accion="CREAR_NOTA",
        recurso_afectado=f"notas:{creada['id_inscripcion']}",
        ip_origen=ip,
        resultado="EXITO",
    )
    return creada


@app.put("/notas/{id_inscripcion}")
def actualizar_nota(
    id_inscripcion: int,
    payload: NotaUpdate,
    request: Request,
    current_user: dict[str, Any] = Depends(get_current_user),
):
    ip = _get_client_ip(request)
    _check_roles_or_audit(
        user=current_user,
        allowed_roles={"DOCENTE", "ADMINISTRATIVO"},
        accion="ACTUALIZAR_NOTA",
        recurso=f"notas:{id_inscripcion}",
        ip_origen=ip,
    )
    if payload.nota_final is None and payload.estado is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Envía nota_final o estado para actualizar la calificación.",
        )

    roles = set(current_user.get("roles", []))
    user_id = current_user.get("id_usuario")

    try:
        with get_db_connection() as conn:
            with conn.cursor(row_factory=dict_row) as cur:
                cur.execute(
                    """
                    SELECT i.id_inscripcion, i.nota_final, i.estado, g.id_docente
                    FROM inscripciones i
                    JOIN grupos g ON g.id_grupo = i.id_grupo
                    WHERE i.id_inscripcion = %s
                    """,
                    (id_inscripcion,),
                )
                existente = cur.fetchone()
                if not existente:
                    raise HTTPException(
                        status_code=status.HTTP_404_NOT_FOUND,
                        detail="Registro de nota/inscripción no encontrado.",
                    )

                if "ADMINISTRATIVO" not in roles and existente["id_docente"] != user_id:
                    _audit_log(
                        id_usuario=user_id,
                        accion="ACTUALIZAR_NOTA",
                        recurso_afectado=f"notas:{id_inscripcion}",
                        ip_origen=ip,
                        resultado="DENEGADO",
                    )
                    raise HTTPException(
                        status_code=status.HTTP_403_FORBIDDEN,
                        detail="Solo puedes calificar estudiantes de tus propios grupos.",
                    )

                nueva_nota = (
                    payload.nota_final
                    if payload.nota_final is not None
                    else existente["nota_final"]
                )
                nuevo_estado = _calcular_estado_nota(nueva_nota, payload.estado)

                cur.execute(
                    """
                    UPDATE inscripciones
                    SET nota_final = %s, estado = %s
                    WHERE id_inscripcion = %s
                    RETURNING
                        id_inscripcion,
                        id_estudiante,
                        id_grupo,
                        nota_final,
                        estado,
                        fecha_registro
                    """,
                    (nueva_nota, nuevo_estado, id_inscripcion),
                )
                actualizada = cur.fetchone()
            conn.commit()
    except HTTPException:
        raise
    except Exception as exc:
        _audit_log(
            id_usuario=user_id,
            accion="ACTUALIZAR_NOTA",
            recurso_afectado=f"notas:{id_inscripcion}",
            ip_origen=ip,
            resultado="ERROR",
        )
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"No se pudo actualizar la nota: {exc}",
        ) from exc

    _audit_log(
        id_usuario=user_id,
        accion="ACTUALIZAR_NOTA",
        recurso_afectado=f"notas:{id_inscripcion}",
        ip_origen=ip,
        resultado="EXITO",
    )
    return actualizada


@app.delete("/notas/{id_inscripcion}")
def eliminar_nota(
    id_inscripcion: int,
    request: Request,
    current_user: dict[str, Any] = Depends(get_current_user),
):
    ip = _get_client_ip(request)
    _check_roles_or_audit(
        user=current_user,
        allowed_roles={"ADMINISTRATIVO"},
        accion="ELIMINAR_NOTA",
        recurso=f"notas:{id_inscripcion}",
        ip_origen=ip,
    )
    try:
        with get_db_connection() as conn:
            with conn.cursor(row_factory=dict_row) as cur:
                cur.execute(
                    """
                    UPDATE inscripciones
                    SET nota_final = NULL, estado = 'INSCRITO'
                    WHERE id_inscripcion = %s
                    RETURNING id_inscripcion, id_estudiante, id_grupo, nota_final, estado
                    """,
                    (id_inscripcion,),
                )
                limpiada = cur.fetchone()
            conn.commit()
    except Exception as exc:
        _audit_log(
            id_usuario=current_user.get("id_usuario"),
            accion="ELIMINAR_NOTA",
            recurso_afectado=f"notas:{id_inscripcion}",
            ip_origen=ip,
            resultado="ERROR",
        )
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"No se pudo limpiar la nota: {exc}",
        ) from exc

    if not limpiada:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Registro de nota/inscripción no encontrado.",
        )

    _audit_log(
        id_usuario=current_user.get("id_usuario"),
        accion="ELIMINAR_NOTA",
        recurso_afectado=f"notas:{id_inscripcion}",
        ip_origen=ip,
        resultado="EXITO",
    )
    return {"mensaje": "Calificación restablecida correctamente.", "registro": limpiada}


# --- CRUD FACTURAS ---

@app.get("/facturas")
def listar_facturas(
    request: Request,
    current_user: dict[str, Any] = Depends(get_current_user),
):
    ip = _get_client_ip(request)
    _check_roles_or_audit(
        user=current_user,
        allowed_roles={"ESTUDIANTE", "ADMINISTRATIVO"},
        accion="LISTAR_FACTURAS",
        recurso="facturas",
        ip_origen=ip,
    )
    roles = set(current_user.get("roles", []))
    es_admin = "ADMINISTRATIVO" in roles

    with get_db_connection() as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            if es_admin:
                cur.execute(
                    """
                    SELECT
                        id_factura,
                        id_estudiante,
                        id_periodo,
                        monto,
                        estado,
                        soporte_pago_ref,
                        fecha_vencimiento,
                        fecha_emision
                    FROM facturas
                    ORDER BY id_factura ASC
                    """
                )
            else:
                cur.execute(
                    """
                    SELECT
                        id_factura,
                        id_estudiante,
                        id_periodo,
                        monto,
                        estado,
                        soporte_pago_ref,
                        fecha_vencimiento,
                        fecha_emision
                    FROM facturas
                    WHERE id_estudiante = %s
                    ORDER BY id_factura ASC
                    """,
                    (current_user.get("id_usuario"),),
                )
            facturas = cur.fetchall()

    _audit_log(
        id_usuario=current_user.get("id_usuario"),
        accion="LISTAR_FACTURAS",
        recurso_afectado="facturas",
        ip_origen=ip,
        resultado="EXITO",
    )
    return facturas


@app.get("/facturas/{id_factura}")
def obtener_factura(
    id_factura: int,
    request: Request,
    current_user: dict[str, Any] = Depends(get_current_user),
):
    ip = _get_client_ip(request)
    _check_roles_or_audit(
        user=current_user,
        allowed_roles={"ESTUDIANTE", "ADMINISTRATIVO"},
        accion="CONSULTAR_FACTURA",
        recurso=f"facturas:{id_factura}",
        ip_origen=ip,
    )
    with get_db_connection() as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute(
                """
                SELECT
                    id_factura,
                    id_estudiante,
                    id_periodo,
                    monto,
                    estado,
                    soporte_pago_ref,
                    fecha_vencimiento,
                    fecha_emision
                FROM facturas
                WHERE id_factura = %s
                """,
                (id_factura,),
            )
            factura = cur.fetchone()

    if not factura:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Factura no encontrada.",
        )

    roles = set(current_user.get("roles", []))
    if "ADMINISTRATIVO" not in roles and factura["id_estudiante"] != current_user.get("id_usuario"):
        _audit_log(
            id_usuario=current_user.get("id_usuario"),
            accion="CONSULTAR_FACTURA",
            recurso_afectado=f"facturas:{id_factura}",
            ip_origen=ip,
            resultado="DENEGADO",
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No puedes consultar facturas de otro estudiante.",
        )

    _audit_log(
        id_usuario=current_user.get("id_usuario"),
        accion="CONSULTAR_FACTURA",
        recurso_afectado=f"facturas:{id_factura}",
        ip_origen=ip,
        resultado="EXITO",
    )
    return factura


@app.post("/facturas", status_code=status.HTTP_201_CREATED)
def crear_factura(
    payload: FacturaCreate,
    request: Request,
    current_user: dict[str, Any] = Depends(get_current_user),
):
    ip = _get_client_ip(request)
    _check_roles_or_audit(
        user=current_user,
        allowed_roles={"ADMINISTRATIVO"},
        accion="CREAR_FACTURA",
        recurso="facturas",
        ip_origen=ip,
    )
    try:
        with get_db_connection() as conn:
            with conn.cursor(row_factory=dict_row) as cur:
                cur.execute(
                    """
                    INSERT INTO facturas (
                        id_estudiante,
                        id_periodo,
                        monto,
                        estado,
                        soporte_pago_ref,
                        fecha_vencimiento,
                        fecha_emision
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, NOW())
                    RETURNING
                        id_factura,
                        id_estudiante,
                        id_periodo,
                        monto,
                        estado,
                        soporte_pago_ref,
                        fecha_vencimiento,
                        fecha_emision
                    """,
                    (
                        payload.id_estudiante,
                        payload.id_periodo,
                        payload.monto,
                        payload.estado.strip().upper(),
                        payload.soporte_pago_ref.strip() if payload.soporte_pago_ref else None,
                        payload.fecha_vencimiento,
                    ),
                )
                creada = cur.fetchone()
            conn.commit()
    except Exception as exc:
        _audit_log(
            id_usuario=current_user.get("id_usuario"),
            accion="CREAR_FACTURA",
            recurso_afectado="facturas",
            ip_origen=ip,
            resultado="ERROR",
        )
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"No se pudo crear la factura: {exc}",
        ) from exc

    _audit_log(
        id_usuario=current_user.get("id_usuario"),
        accion="CREAR_FACTURA",
        recurso_afectado=f"facturas:{creada['id_factura']}",
        ip_origen=ip,
        resultado="EXITO",
    )
    return creada


@app.put("/facturas/{id_factura}")
def actualizar_factura(
    id_factura: int,
    payload: FacturaUpdate,
    request: Request,
    current_user: dict[str, Any] = Depends(get_current_user),
):
    ip = _get_client_ip(request)
    _check_roles_or_audit(
        user=current_user,
        allowed_roles={"ESTUDIANTE", "ADMINISTRATIVO"},
        accion="ACTUALIZAR_FACTURA",
        recurso=f"facturas:{id_factura}",
        ip_origen=ip,
    )

    roles = set(current_user.get("roles", []))
    es_admin = "ADMINISTRATIVO" in roles

    with get_db_connection() as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute(
                """
                SELECT id_factura, id_estudiante, estado
                FROM facturas
                WHERE id_factura = %s
                """,
                (id_factura,),
            )
            existente = cur.fetchone()

    if not existente:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Factura no encontrada.",
        )

    if not es_admin:
        if existente["id_estudiante"] != current_user.get("id_usuario"):
            _audit_log(
                id_usuario=current_user.get("id_usuario"),
                accion="ACTUALIZAR_FACTURA",
                recurso_afectado=f"facturas:{id_factura}",
                ip_origen=ip,
                resultado="DENEGADO",
            )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="No puedes modificar facturas de otro estudiante.",
            )
        if payload.monto is not None or payload.fecha_vencimiento is not None:
            _audit_log(
                id_usuario=current_user.get("id_usuario"),
                accion="ACTUALIZAR_FACTURA",
                recurso_afectado=f"facturas:{id_factura}",
                ip_origen=ip,
                resultado="DENEGADO",
            )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Un estudiante solo puede registrar soporte de pago o actualizar su estado de soporte.",
            )
        if payload.soporte_pago_ref is None and payload.estado is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Envía soporte_pago_ref para actualizar tu factura.",
            )

    campos = []
    valores = []
    if payload.monto is not None and es_admin:
        campos.append("monto = %s")
        valores.append(payload.monto)
    if payload.fecha_vencimiento is not None and es_admin:
        campos.append("fecha_vencimiento = %s")
        valores.append(payload.fecha_vencimiento)
    if payload.soporte_pago_ref is not None:
        campos.append("soporte_pago_ref = %s")
        valores.append(payload.soporte_pago_ref.strip())
        if payload.estado is None and not es_admin:
            campos.append("estado = %s")
            valores.append("PENDIENTE_VERIFICACION")
    if payload.estado is not None:
        campos.append("estado = %s")
        valores.append(payload.estado.strip().upper())

    if not campos:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Envía al menos un campo para actualizar.",
        )

    valores.append(id_factura)
    try:
        with get_db_connection() as conn:
            with conn.cursor(row_factory=dict_row) as cur:
                cur.execute(
                    f"""
                    UPDATE facturas
                    SET {", ".join(campos)}
                    WHERE id_factura = %s
                    RETURNING
                        id_factura,
                        id_estudiante,
                        id_periodo,
                        monto,
                        estado,
                        soporte_pago_ref,
                        fecha_vencimiento,
                        fecha_emision
                    """,
                    valores,
                )
                actualizada = cur.fetchone()
            conn.commit()
    except Exception as exc:
        _audit_log(
            id_usuario=current_user.get("id_usuario"),
            accion="ACTUALIZAR_FACTURA",
            recurso_afectado=f"facturas:{id_factura}",
            ip_origen=ip,
            resultado="ERROR",
        )
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"No se pudo actualizar la factura: {exc}",
        ) from exc

    _audit_log(
        id_usuario=current_user.get("id_usuario"),
        accion="ACTUALIZAR_FACTURA",
        recurso_afectado=f"facturas:{id_factura}",
        ip_origen=ip,
        resultado="EXITO",
    )
    return actualizada


@app.delete("/facturas/{id_factura}")
def eliminar_factura(
    id_factura: int,
    request: Request,
    current_user: dict[str, Any] = Depends(get_current_user),
):
    ip = _get_client_ip(request)
    _check_roles_or_audit(
        user=current_user,
        allowed_roles={"ADMINISTRATIVO"},
        accion="ELIMINAR_FACTURA",
        recurso=f"facturas:{id_factura}",
        ip_origen=ip,
    )
    try:
        with get_db_connection() as conn:
            with conn.cursor(row_factory=dict_row) as cur:
                cur.execute(
                    """
                    DELETE FROM facturas
                    WHERE id_factura = %s
                    RETURNING id_factura
                    """,
                    (id_factura,),
                )
                eliminada = cur.fetchone()
            conn.commit()
    except Exception as exc:
        _audit_log(
            id_usuario=current_user.get("id_usuario"),
            accion="ELIMINAR_FACTURA",
            recurso_afectado=f"facturas:{id_factura}",
            ip_origen=ip,
            resultado="ERROR",
        )
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"No se pudo eliminar la factura: {exc}",
        ) from exc

    if not eliminada:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Factura no encontrada.",
        )

    _audit_log(
        id_usuario=current_user.get("id_usuario"),
        accion="ELIMINAR_FACTURA",
        recurso_afectado=f"facturas:{id_factura}",
        ip_origen=ip,
        resultado="EXITO",
    )
    return {"mensaje": "Factura eliminada correctamente.", "id_factura": id_factura}


# --- GESTION DE USUARIOS, CONTRASENAS Y ROLES ---

def _obtener_roles_usuario(cur, id_usuario: int) -> list[str]:
    cur.execute(
        """
        SELECT r.nombre_rol
        FROM usuario_roles ur
        JOIN roles r ON r.id_rol = ur.id_rol
        WHERE ur.id_usuario = %s
        ORDER BY r.nombre_rol ASC
        """,
        (id_usuario,),
    )
    return [row["nombre_rol"] for row in cur.fetchall()]


def _resolver_roles_ids(cur, roles_solicitados: list[str]) -> list[int]:
    limpios = sorted({r.strip().upper() for r in roles_solicitados if r and r.strip()})
    if not limpios:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Debes indicar al menos un rol v?lido.",
        )
    cur.execute(
        """
        SELECT id_rol, UPPER(nombre_rol) AS nombre_rol
        FROM roles
        WHERE UPPER(nombre_rol) = ANY(%s)
        """,
        (limpios,),
    )
    encontrados = cur.fetchall()
    mapa = {row["nombre_rol"]: row["id_rol"] for row in encontrados}
    faltantes = [r for r in limpios if r not in mapa]
    if faltantes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Roles no encontrados en BD: {faltantes}.",
        )
    return [mapa[r] for r in limpios]


@app.get("/usuarios")
def listar_usuarios(
    request: Request,
    current_user: dict[str, Any] = Depends(get_current_user),
):
    ip = _get_client_ip(request)
    _check_roles_or_audit(
        user=current_user,
        allowed_roles={"ADMINISTRATIVO"},
        accion="LISTAR_USUARIOS",
        recurso="usuarios",
        ip_origen=ip,
    )
    with get_db_connection() as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute(
                """
                SELECT
                    id_usuario,
                    codigo_institucional,
                    correo,
                    nombre_completo,
                    telefono,
                    direccion,
                    contacto_emergencia,
                    activo,
                    fecha_creacion
                FROM usuarios
                ORDER BY id_usuario ASC
                """
            )
            usuarios = cur.fetchall()
            for u in usuarios:
                u["roles"] = _obtener_roles_usuario(cur, u["id_usuario"])

            cur.execute("SELECT id_rol, nombre_rol FROM roles ORDER BY nombre_rol ASC")
            roles_catalogo = cur.fetchall()

    _audit_log(
        id_usuario=current_user.get("id_usuario"),
        accion="LISTAR_USUARIOS",
        recurso_afectado="usuarios",
        ip_origen=ip,
        resultado="EXITO",
    )
    return {"usuarios": usuarios, "roles_disponibles": roles_catalogo}


@app.post("/usuarios", status_code=status.HTTP_201_CREATED)
def crear_usuario(
    payload: UsuarioCreate,
    request: Request,
    current_user: dict[str, Any] = Depends(get_current_user),
):
    ip = _get_client_ip(request)
    _check_roles_or_audit(
        user=current_user,
        allowed_roles={"ADMINISTRATIVO"},
        accion="CREAR_USUARIO",
        recurso="usuarios",
        ip_origen=ip,
    )
    try:
        pwd_hash = hash_password(payload.password)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc

    correo_limpio = payload.correo.strip().lower()
    codigo_limpio = payload.codigo_institucional.strip()

    try:
        with get_db_connection() as conn:
            with conn.cursor(row_factory=dict_row) as cur:
                cur.execute(
                    "SELECT id_usuario FROM usuarios WHERE LOWER(correo) = %s",
                    (correo_limpio,),
                )
                if cur.fetchone():
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail="Ya existe un usuario con ese correo.",
                    )

                cur.execute(
                    "SELECT id_usuario FROM usuarios WHERE codigo_institucional = %s",
                    (codigo_limpio,),
                )
                if cur.fetchone():
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail="Ya existe un usuario con ese c?digo institucional.",
                    )

                role_ids = _resolver_roles_ids(cur, payload.roles)

                cur.execute(
                    """
                    INSERT INTO usuarios (
                        codigo_institucional,
                        correo,
                        password_hash,
                        nombre_completo,
                        telefono,
                        direccion,
                        contacto_emergencia,
                        activo,
                        fecha_creacion,
                        fecha_actualizacion
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, NOW(), NOW())
                    RETURNING
                        id_usuario,
                        codigo_institucional,
                        correo,
                        nombre_completo,
                        telefono,
                        direccion,
                        contacto_emergencia,
                        activo,
                        fecha_creacion
                    """,
                    (
                        codigo_limpio,
                        correo_limpio,
                        pwd_hash,
                        payload.nombre_completo.strip(),
                        payload.telefono.strip() if payload.telefono else None,
                        payload.direccion.strip() if payload.direccion else None,
                        payload.contacto_emergencia.strip() if payload.contacto_emergencia else None,
                        payload.activo,
                    ),
                )
                creado = cur.fetchone()

                for rid in role_ids:
                    cur.execute(
                        """
                        INSERT INTO usuario_roles (id_usuario, id_rol)
                        VALUES (%s, %s)
                        ON CONFLICT DO NOTHING
                        """,
                        (creado["id_usuario"], rid),
                    )

                creado["roles"] = _obtener_roles_usuario(cur, creado["id_usuario"])
            conn.commit()
    except HTTPException:
        raise
    except Exception as exc:
        _audit_log(
            id_usuario=current_user.get("id_usuario"),
            accion="CREAR_USUARIO",
            recurso_afectado="usuarios",
            ip_origen=ip,
            resultado="ERROR",
        )
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"No se pudo crear el usuario: {exc}",
        ) from exc

    _audit_log(
        id_usuario=current_user.get("id_usuario"),
        accion="CREAR_USUARIO",
        recurso_afectado=f"usuarios:{creado['id_usuario']}",
        ip_origen=ip,
        resultado="EXITO",
    )
    return creado


@app.put("/usuarios/{id_usuario}/password")
def actualizar_password_usuario(
    id_usuario: int,
    payload: UsuarioPasswordUpdate,
    request: Request,
    current_user: dict[str, Any] = Depends(get_current_user),
):
    ip = _get_client_ip(request)
    _check_roles_or_audit(
        user=current_user,
        allowed_roles={"ADMINISTRATIVO"},
        accion="ACTUALIZAR_PASSWORD_USUARIO",
        recurso=f"usuarios:{id_usuario}",
        ip_origen=ip,
    )
    try:
        pwd_hash = hash_password(payload.password)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc

    try:
        with get_db_connection() as conn:
            with conn.cursor(row_factory=dict_row) as cur:
                cur.execute(
                    """
                    UPDATE usuarios
                    SET password_hash = %s, fecha_actualizacion = NOW()
                    WHERE id_usuario = %s
                    RETURNING id_usuario, correo, nombre_completo, activo
                    """,
                    (pwd_hash, id_usuario),
                )
                actualizado = cur.fetchone()
            conn.commit()
    except Exception as exc:
        _audit_log(
            id_usuario=current_user.get("id_usuario"),
            accion="ACTUALIZAR_PASSWORD_USUARIO",
            recurso_afectado=f"usuarios:{id_usuario}",
            ip_origen=ip,
            resultado="ERROR",
        )
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"No se pudo actualizar la contrase?a: {exc}",
        ) from exc

    if not actualizado:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Usuario no encontrado.",
        )

    _audit_log(
        id_usuario=current_user.get("id_usuario"),
        accion="ACTUALIZAR_PASSWORD_USUARIO",
        recurso_afectado=f"usuarios:{id_usuario}",
        ip_origen=ip,
        resultado="EXITO",
    )
    return {"mensaje": "Contrase?a actualizada correctamente.", "usuario": actualizado}


@app.put("/usuarios/{id_usuario}/roles")
def actualizar_roles_usuario(
    id_usuario: int,
    payload: UsuarioRolesUpdate,
    request: Request,
    current_user: dict[str, Any] = Depends(get_current_user),
):
    ip = _get_client_ip(request)
    _check_roles_or_audit(
        user=current_user,
        allowed_roles={"ADMINISTRATIVO"},
        accion="ACTUALIZAR_ROLES_USUARIO",
        recurso=f"usuarios:{id_usuario}",
        ip_origen=ip,
    )
    try:
        with get_db_connection() as conn:
            with conn.cursor(row_factory=dict_row) as cur:
                cur.execute(
                    "SELECT id_usuario, correo, nombre_completo FROM usuarios WHERE id_usuario = %s",
                    (id_usuario,),
                )
                usuario = cur.fetchone()
                if not usuario:
                    raise HTTPException(
                        status_code=status.HTTP_404_NOT_FOUND,
                        detail="Usuario no encontrado.",
                    )

                role_ids = _resolver_roles_ids(cur, payload.roles)

                cur.execute("DELETE FROM usuario_roles WHERE id_usuario = %s", (id_usuario,))
                for rid in role_ids:
                    cur.execute(
                        "INSERT INTO usuario_roles (id_usuario, id_rol) VALUES (%s, %s)",
                        (id_usuario, rid),
                    )
                roles_finales = _obtener_roles_usuario(cur, id_usuario)
            conn.commit()
    except HTTPException:
        raise
    except Exception as exc:
        _audit_log(
            id_usuario=current_user.get("id_usuario"),
            accion="ACTUALIZAR_ROLES_USUARIO",
            recurso_afectado=f"usuarios:{id_usuario}",
            ip_origen=ip,
            resultado="ERROR",
        )
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"No se pudieron actualizar los roles: {exc}",
        ) from exc

    _audit_log(
        id_usuario=current_user.get("id_usuario"),
        accion="ACTUALIZAR_ROLES_USUARIO",
        recurso_afectado=f"usuarios:{id_usuario}",
        ip_origen=ip,
        resultado="EXITO",
    )
    return {
        "mensaje": "Roles actualizados correctamente.",
        "id_usuario": id_usuario,
        "correo": usuario["correo"],
        "roles": roles_finales,
    }


@app.get("/personas")
def listar_personas(current_user: dict[str, Any] = Depends(get_current_user)):
    with get_db_connection() as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute(
                """
                SELECT
                    u.id_usuario,
                    u.codigo_institucional,
                    u.nombre_completo,
                    COALESCE(u.semestre_actual, 1) AS semestre_actual,
                    COALESCE(
                        ARRAY_AGG(DISTINCT r.nombre_rol) FILTER (WHERE r.nombre_rol IS NOT NULL),
                        '{}'
                    ) AS roles
                FROM usuarios u
                LEFT JOIN usuario_roles ur ON ur.id_usuario = u.id_usuario
                LEFT JOIN roles r ON r.id_rol = ur.id_rol
                WHERE u.activo = TRUE
                GROUP BY u.id_usuario, u.codigo_institucional, u.nombre_completo, u.semestre_actual
                ORDER BY u.id_usuario ASC
                """
            )
            rows = cur.fetchall()
    return {"personas": rows}


class GenerarMatriculaFacturaIn(BaseModel):
    id_estudiante: int | None = None
    id_periodo: int | None = None
    id_grupos: list[int] | None = None
    valor_credito: float = 180000.0


@app.post("/facturas/generar-matricula", status_code=201)
def generar_factura_matricula(
    payload: GenerarMatriculaFacturaIn,
    request: Request,
    current_user: dict[str, Any] = Depends(get_current_user),
):
    ip = _get_client_ip(request)
    roles = set(current_user.get("roles", []))
    if not (roles & {"ESTUDIANTE", "ADMINISTRATIVO"}):
        _audit_log(
            id_usuario=current_user.get("id_usuario"),
            accion="GENERAR_FACTURA_MATRICULA",
            recurso_afectado="facturas",
            ip_origen=ip,
            resultado="DENEGADO",
        )
        raise HTTPException(status_code=403, detail="No autorizado para generar factura de matricula")

    target_student_id = (
        int(payload.id_estudiante)
        if ("ADMINISTRATIVO" in roles and payload.id_estudiante is not None)
        else int(current_user.get("id_usuario"))
    )
    valor_credito = max(10000.0, float(payload.valor_credito or 180000.0))

    with get_db_connection() as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute(
                """
                SELECT id_usuario, nombre_completo, COALESCE(semestre_actual, 1) AS semestre_actual
                FROM usuarios
                WHERE id_usuario = %s
                """,
                (target_student_id,),
            )
            estudiante = cur.fetchone()
            if not estudiante:
                raise HTTPException(status_code=404, detail="Estudiante no encontrado")

            id_periodo = payload.id_periodo
            if not id_periodo:
                cur.execute("SELECT id_periodo FROM periodos_academicos WHERE activo = TRUE ORDER BY id_periodo ASC LIMIT 1")
                p = cur.fetchone()
                if not p:
                    cur.execute("SELECT id_periodo FROM periodos_academicos ORDER BY id_periodo ASC LIMIT 1")
                    p = cur.fetchone()
                id_periodo = int(p["id_periodo"]) if p else 1

            total_creditos = 0
            if payload.id_grupos:
                cur.execute(
                    """
                    SELECT COALESCE(SUM(m.creditos), 0) AS creditos
                    FROM grupos g
                    JOIN materias m ON m.id_materia = g.id_materia
                    WHERE g.id_grupo = ANY(%s)
                    """,
                    (payload.id_grupos,),
                )
                row_cr = cur.fetchone()
                total_creditos = int(row_cr["creditos"] or 0) if row_cr else 0

            if total_creditos <= 0:
                cur.execute(
                    """
                    SELECT COALESCE(SUM(m.creditos), 0) AS creditos
                    FROM inscripciones i
                    JOIN grupos g ON g.id_grupo = i.id_grupo
                    JOIN materias m ON m.id_materia = g.id_materia
                    WHERE i.id_estudiante = %s
                    """,
                    (target_student_id,),
                )
                row_ins = cur.fetchone()
                total_creditos = int(row_ins["creditos"] or 0) if row_ins else 0

            if total_creditos <= 0:
                sem_actual = int(estudiante.get("semestre_actual") or 1)
                cur.execute(
                    """
                    SELECT COALESCE(SUM(m.creditos), 0) AS creditos
                    FROM materias m
                    WHERE COALESCE(m.semestre, 1) = %s
                    """,
                    (sem_actual,),
                )
                row_sem = cur.fetchone()
                total_creditos = int(row_sem["creditos"] or 0) if row_sem else 0

            if total_creditos <= 0:
                total_creditos = 15

            monto_total = round(float(total_creditos) * valor_credito, 2)
            if monto_total <= 0:
                monto_total = valor_credito * 15

            cur.execute(
                """
                INSERT INTO facturas (
                    id_estudiante,
                    id_periodo,
                    monto,
                    estado,
                    fecha_vencimiento
                )
                VALUES (
                    %s,
                    %s,
                    %s,
                    'PENDIENTE',
                    (CURRENT_DATE + INTERVAL '15 days')::date
                )
                RETURNING
                    id_factura,
                    id_estudiante,
                    id_periodo,
                    monto,
                    estado,
                    soporte_pago_ref,
                    fecha_vencimiento,
                    fecha_emision
                """,
                (target_student_id, id_periodo, monto_total),
            )
            factura_creada = cur.fetchone()
            conn.commit()

    _audit_log(
        id_usuario=current_user.get("id_usuario"),
        accion="GENERAR_FACTURA_MATRICULA",
        recurso_afectado=f"facturas:{factura_creada['id_factura']}",
        ip_origen=ip,
        resultado="EXITOSO",
    )

    return {
        "factura": factura_creada,
        "creditos_calculados": total_creditos,
        "semestre_estudiante": int(estudiante.get("semestre_actual") or 1),
    }