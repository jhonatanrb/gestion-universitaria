from getpass import getpass
from src.auth import AuthenticationError, authenticate_user
from src.rbac import PermissionDeniedError
from src.servicios import consultar_resumen_academico, registrar_nota_prueba


def main():
    correo = input("Correo para probar RBAC: ").strip()
    clave = getpass("Contraseña: ")

    try:
        sesion = authenticate_user(correo, clave)
    except AuthenticationError as exc:
        print("Fallo de login:", exc)
        return

    uid = sesion["id_usuario"]
    print(f"\nSesión activa: {sesion['nombre_completo']} ({uid}) | Roles: {sesion['roles']}")

    resumen = consultar_resumen_academico(uid)
    print("Resumen permitido:", resumen["usuario"]["correo"])

    try:
        nota_res = registrar_nota_prueba(id_usuario_solicitante=uid, id_estudiante=7, nota=4.5)
        print("Registro de nota permitido:", nota_res)
    except PermissionDeniedError as exc:
        print("Bloqueado por RBAC (esperado si no es DOCENTE/ADMINISTRATIVO):", exc)


if __name__ == "__main__":
    main()
