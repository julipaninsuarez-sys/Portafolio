"""
Demo de CHECKPOINT en un paso.

Hace todo lo necesario para mostrar el sistema y abre el navegador:
  1. crea el entorno virtual (.venv) e instala las dependencias, si faltan;
  2. arma una base de demostración NUEVA en la carpeta .demo/ (no toca db.sqlite3 ni el .env);
  3. carga los datos de ejemplo (cargar_demo), con los usuarios duenio y recepcion;
  4. levanta el servidor y abre la portada.

Cada vez que se abre, la demo arranca de cero, con fechas relativas al día de hoy.

Uso:   Windows: doble clic en DEMO.bat   ·   Linux o macOS: python3 demo.py
Para cerrarla: Ctrl+C en la ventana, o cerrar la ventana.
"""

import os
import secrets
import shutil
import socket
import subprocess
import sys
import threading
import webbrowser
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
VENV_DIR = BASE_DIR / ".venv"
DATOS_DIR = BASE_DIR / ".demo"  # base, fotos y comprobantes de la demo (DJANGO_DATOS, D-72)
CLAVE_DEMO = "demo2026"  # clave de duenio y recepcion; solo vale para esta base local


def paso(texto):
    print(f"\n==> {texto}", flush=True)


def correr(*args, env=None):
    subprocess.run([str(a) for a in args], cwd=BASE_DIR, env=env, check=True)


def python_del_entorno():
    if os.name == "nt":
        return VENV_DIR / "Scripts" / "python.exe"
    return VENV_DIR / "bin" / "python"


def preparar_entorno():
    """Crea .venv e instala requirements.txt solo si hace falta."""
    python = python_del_entorno()
    if not python.exists():
        paso("Creando el entorno virtual (.venv). Solo la primera vez")
        correr(sys.executable, "-m", "venv", VENV_DIR)
    instalado = subprocess.run(
        [str(python), "-c", "import django, dotenv, PIL"], capture_output=True
    ).returncode == 0
    if not instalado:
        paso("Instalando las dependencias. Solo la primera vez y hace falta internet")
        correr(python, "-m", "pip", "install", "--disable-pip-version-check", "-q",
               "-r", BASE_DIR / "requirements.txt")
    return python


def puerto_libre(desde=8000):
    for puerto in range(desde, desde + 20):
        with socket.socket() as s:
            if s.connect_ex(("127.0.0.1", puerto)) != 0:
                return puerto
    sys.exit("No hay un puerto libre entre 8000 y 8019.")


def base_nueva():
    """Borra la demo anterior para que cada presentación arranque igual."""
    try:
        shutil.rmtree(DATOS_DIR)
    except FileNotFoundError:
        pass
    except OSError:
        sys.exit("No se pudo borrar la demo anterior: seguramente sigue abierta en otra ventana. "
                 "Cerrala y volvé a abrir la demo.")
    DATOS_DIR.mkdir()


def main():
    if sys.version_info < (3, 13):
        sys.exit(f"Hace falta Python 3.13 o superior (este es {sys.version.split()[0]}).")

    python = preparar_entorno()

    # Variables de la demo. Ganan sobre el .env (python-dotenv no pisa las que ya existen),
    # así que la demo funciona aunque no haya .env o tenga otros valores.
    env = os.environ.copy()
    env.update({
        "DJANGO_DATOS": str(DATOS_DIR),
        "DJANGO_DEBUG": "True",
        "DJANGO_SECRET_KEY": secrets.token_urlsafe(50),
        "DJANGO_ALLOWED_HOSTS": "localhost,127.0.0.1",
        "DEMO_CLAVE": CLAVE_DEMO,
        "PYTHONUTF8": "1",
    })

    paso("Armando una base nueva con los datos de ejemplo")
    base_nueva()
    correr(python, "manage.py", "migrate", "--noinput", "-v", "0", env=env)
    correr(python, "manage.py", "cargar_demo", env=env)

    puerto = puerto_libre()
    url = f"http://127.0.0.1:{puerto}/"
    print(f"""
============================================================
  CHECKPOINT · la demo está lista

  Página pública:  {url}
  Personal:        {url}accounts/login/

     Dueño       usuario: duenio      clave: {CLAVE_DEMO}
     Recepción   usuario: recepcion   clave: {CLAVE_DEMO}

  Para cerrarla: Ctrl+C o cerrar esta ventana.
============================================================
""", flush=True)

    threading.Timer(2.0, webbrowser.open, [url]).start()
    try:
        correr(python, "manage.py", "runserver", f"127.0.0.1:{puerto}", "--noreload", env=env)
    except KeyboardInterrupt:
        print("\nDemo cerrada.")


if __name__ == "__main__":
    try:
        main()
    except subprocess.CalledProcessError as error:
        sys.exit(f"\nFalló un paso de la demo (código {error.returncode}). Revisá el mensaje de arriba.")
