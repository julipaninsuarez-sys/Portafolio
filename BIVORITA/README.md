# Bivorita

Juego de la serpiente (Snake) para la consola de Windows, escrito en C.
Trabajo Integrador Final de Programación 1, UTN, 2026.

![Fin de una partida en dificultad media, con 35 puntos](docs/capturas/partida.png)

## Características

- Tres dificultades, que cambian la velocidad y la cantidad de obstáculos (0, 5 o 15).
- El juego se acelera con cada manzana.
- Ranking guardado en un archivo de texto, con el mejor puntaje de cada jugador ([ver captura](docs/capturas/ranking.png)).

## Demo en un paso

En Windows, doble clic en `DEMO.bat`: abre el ejecutable incluido, sin instalar nada. No necesita usuarios ni claves.

La demo empieza siempre con el ranking vacío. Para conservar los puntajes entre partidas, abrí `bivorita.exe` directamente.

**Controles:** `W` `A` `S` `D` para moverse y `X` para salir.

## Cómo compilarlo

Hace falta GCC (por ejemplo, con [MSYS2](https://www.msys2.org/)). Desde esta carpeta:

```bash
gcc -I include -o bivorita.exe src/*.c
./bivorita.exe
```

## Cómo está hecho

- **Serpiente:** lista enlazada con memoria dinámica. Al avanzar se agrega un nodo en la cabeza y, si no comió, se libera el de la cola.
- **Tablero:** matriz de 20x40 con el contenido de cada casilla.
- **Ranking:** otra lista enlazada, que se carga desde el archivo y se vuelve a guardar al terminar la partida.

| Módulo | Responsabilidad |
| --- | --- |
| `main.c` | Menús y bucle principal del juego |
| `snake.c` | Movimiento, crecimiento y choque con el propio cuerpo |
| `tablero.c` | Límites, manzanas y obstáculos |
| `teclado.c` | Lectura de teclas sin frenar el juego |
| `visuales.c` | Dibujo y colores en la consola |
| `jugadores.c` | Ranking y manejo del archivo |

El diseño completo está en el [informe del trabajo](docs/informe_Sneik.pdf).

## Equipo

- **Julián Panin Suárez:** lógica de la serpiente, memoria dinámica y control de teclado.
- **Jenaro Ceccacci:** tablero, ranking e integración de los módulos.
- **Federico Camerini:** organización modular del proyecto e investigación de las librerías de consola.
