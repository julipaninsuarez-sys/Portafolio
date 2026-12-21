# Portafolio: reglas para agregar un proyecto

Todo proyecto de este repo tiene que poder mostrarse en un paso, sin configurar nada.

Al agregar o actualizar un proyecto:

1. Va en su propia carpeta en la raíz (`NOMBRE/`), con su propio README.
2. Trae un lanzador de demo en esa carpeta:
   - `DEMO.bat` para Windows (doble clic), con finales de línea CRLF;
   - un equivalente para Linux o macOS (`demo.py`, `demo.sh`, …) cuando el stack lo permita.

   El lanzador instala lo que falte la primera vez, carga datos de ejemplo, levanta la app, abre el navegador e imprime cómo entrar (dirección, usuarios y claves de prueba).
3. La demo no necesita `.env` ni secretos reales: genera los que hagan falta o usa valores de demo. No toca los datos de trabajo: usa su propia carpeta (por ejemplo `.demo/`), ignorada por git, y arranca de cero cada vez.
4. El README del proyecto tiene una sección "Demo en un paso" con los usuarios de prueba.
5. Se agrega una fila a la tabla "Proyectos" del README de la raíz.
6. No se suben `.env`, bases de datos, entornos virtuales, archivos subidos por usuarios ni material privado. Cada proyecto trae su `.gitignore`; el de la raíz es la red de seguridad.
7. Antes de subirlo, se prueba la demo desde la copia del repo (sin `.venv` ni datos previos), como la abriría otra persona.
8. Al copiar un proyecto acá, se copian solo los archivos que pasan su `.gitignore` (por ejemplo, con `git checkout-index` desde un repo local del proyecto).

Referencia: `CHECKPOINT/DEMO.bat` y `CHECKPOINT/demo.py`.
