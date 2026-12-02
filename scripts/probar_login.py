from getpass import getpass
from src.auth import AuthenticationError, authenticate_user


def main():
    correo = input("Correo del usuario: ").strip()
    clave = getpass("Contraseña: ")
    try:
        sesion = authenticate_user(correo, clave)
        print("Login exitoso:", sesion)
    except AuthenticationError as exc:
        print("Error de autenticación:", exc)


if __name__ == "__main__":
    main()
