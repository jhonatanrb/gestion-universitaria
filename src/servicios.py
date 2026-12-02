from src.db import get_db_connection
from src.rbac import PermissionDeniedError, registrar_auditoria, require_roles


def consultar_resumen_academico(id_usuario_solicitante: int, cliente_origen: str = "ESCRITORIO") -> dict:
    accion = "CONSULTAR_RESUMEN_ACADEMICO"
    recurso = f"usuario:{id_usuario_solicitante}"
    try:
        roles = sorted(require_roles(id_usuario_solicitante, {"ESTUDIANTE", "DOCENTE", "ADMINISTRATIVO"}))
        with get_db_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT id_usuario, correo, nombre_completo FROM usuarios WHERE id_usuario = %s",
                    (id_usuario_solicitante,),
                )
                usuario = cur.fetchone()

        registrar_auditoria(
            id_usuario=id_usuario_solicitante,
            accion=accion,
            recurso_afectado=recurso,
            resultado="EXITO",
            cliente_origen=cliente_origen,
        )
        return {"usuario": usuario, "roles": roles}
    except PermissionDeniedError:
        registrar_auditoria(
            id_usuario=id_usuario_solicitante,
            accion=accion,
            recurso_afectado=recurso,
            resultado="DENEGADO",
            cliente_origen=cliente_origen,
        )
        raise


def registrar_nota_prueba(
    id_usuario_solicitante: int,
    id_estudiante: int,
    nota: float,
    cliente_origen: str = "ESCRITORIO",
) -> dict:
    accion = "REGISTRAR_NOTA"
    recurso = f"estudiante:{id_estudiante}"
    try:
        require_roles(id_usuario_solicitante, {"DOCENTE", "ADMINISTRATIVO"})
        registrar_auditoria(
            id_usuario=id_usuario_solicitante,
            accion=accion,
            recurso_afectado=recurso,
            resultado="EXITO",
            cliente_origen=cliente_origen,
        )
        return {
            "estado": "REGISTRADA",
            "id_estudiante": id_estudiante,
            "nota": nota,
            "registrado_por": id_usuario_solicitante,
        }
    except PermissionDeniedError:
        registrar_auditoria(
            id_usuario=id_usuario_solicitante,
            accion=accion,
            recurso_afectado=recurso,
            resultado="DENEGADO",
            cliente_origen=cliente_origen,
        )
        raise
