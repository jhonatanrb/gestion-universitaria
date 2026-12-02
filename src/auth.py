from src.db import get_db_connection
from src.rbac import get_user_roles, registrar_auditoria
from src.security import verify_password


class AuthenticationError(Exception):
    """Se lanza cuando las credenciales no son válidas o el usuario está inactivo."""


def authenticate_user(
    correo: str,
    password_plana: str,
    ip_origen: str = "127.0.0.1",
    cliente_origen: str = "ESCRITORIO",
) -> dict:
    correo_limpio = correo.strip().lower()
    sql = """
        SELECT id_usuario, correo, nombre_completo, password_hash, activo
        FROM usuarios
        WHERE LOWER(correo) = %s
    """
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(sql, (correo_limpio,))
            user = cur.fetchone()

    if not user or not user["activo"]:
        registrar_auditoria(
            id_usuario=user["id_usuario"] if user else None,
            accion="LOGIN",
            recurso_afectado=f"usuario:{correo_limpio}",
            resultado="DENEGADO",
            ip_origen=ip_origen,
            cliente_origen=cliente_origen,
        )
        raise AuthenticationError("Credenciales inválidas o usuario inactivo.")

    if not verify_password(password_plana, user["password_hash"]):
        registrar_auditoria(
            id_usuario=user["id_usuario"],
            accion="LOGIN",
            recurso_afectado=f"usuario:{correo_limpio}",
            resultado="DENEGADO",
            ip_origen=ip_origen,
            cliente_origen=cliente_origen,
        )
        raise AuthenticationError("Credenciales inválidas o usuario inactivo.")

    roles = sorted(get_user_roles(user["id_usuario"]))
    registrar_auditoria(
        id_usuario=user["id_usuario"],
        accion="LOGIN",
        recurso_afectado=f"usuario:{correo_limpio}",
        resultado="EXITO",
        ip_origen=ip_origen,
        cliente_origen=cliente_origen,
    )
    return {
        "id_usuario": user["id_usuario"],
        "correo": user["correo"],
        "nombre_completo": user["nombre_completo"],
        "roles": roles,
    }
