from typing import Iterable
from src.db import get_db_connection


class PermissionDeniedError(Exception):
    """Se lanza cuando el usuario no posee el rol requerido."""


def get_user_roles(id_usuario: int) -> set[str]:
    sql = """
        SELECT r.nombre_rol
        FROM usuario_roles ur
        JOIN roles r ON r.id_rol = ur.id_rol
        JOIN usuarios u ON u.id_usuario = ur.id_usuario
        WHERE u.id_usuario = %s AND u.activo = TRUE
    """
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(sql, (id_usuario,))
            rows = cur.fetchall()
    return {row["nombre_rol"] for row in rows}


def require_roles(id_usuario: int, allowed_roles: Iterable[str]) -> set[str]:
    allowed = {role.upper() for role in allowed_roles}
    user_roles = get_user_roles(id_usuario)
    if not (user_roles & allowed):
        raise PermissionDeniedError(
            f"Acceso denegado. Roles requeridos: {sorted(allowed)}; roles actuales: {sorted(user_roles)}"
        )
    return user_roles


def registrar_auditoria(
    id_usuario: int | None,
    accion: str,
    recurso_afectado: str,
    resultado: str = "EXITO",
    ip_origen: str = "127.0.0.1",
    cliente_origen: str = "ESCRITORIO",
) -> None:
    sql = """
        INSERT INTO logs_auditoria (
            id_usuario, accion, recurso_afectado, ip_origen, cliente_origen, resultado
        )
        VALUES (%s, %s, %s, %s, %s, %s)
    """
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                sql,
                (id_usuario, accion, recurso_afectado, ip_origen, cliente_origen, resultado),
            )
