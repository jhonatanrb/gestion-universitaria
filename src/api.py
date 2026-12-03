from typing import Any

from fastapi import Depends, FastAPI, HTTPException, Request, status
from psycopg.rows import dict_row
from pydantic import BaseModel, EmailStr, Field

from src.auth import AuthenticationError, authenticate_user
from src.db import get_db_connection
from src.jwt_utils import create_access_token, get_current_user
from src.rbac import PermissionDeniedError

app = FastAPI(
    title="API Gestión Universitaria",
    version="0.4.0",
    description="Backend con PostgreSQL, JWT, RBAC y auditoría.",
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
