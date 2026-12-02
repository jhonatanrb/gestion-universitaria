from src.db import get_db_connection
from src.rbac import get_user_roles


def main():
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT current_user AS usuario_bd, current_database() AS base_datos;")
            info = cur.fetchone()
            print("Conexión exitosa:", info)

            cur.execute("SELECT id_usuario, correo, nombre_completo FROM usuarios ORDER BY id_usuario;")
            usuarios = cur.fetchall()

    for u in usuarios:
        roles = sorted(get_user_roles(u["id_usuario"]))
        print(f"- Usuario #{u['id_usuario']} ({u['correo']}): roles = {roles}")


if __name__ == "__main__":
    main()
