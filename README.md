# MacroLab

Macros para juegos basadas en lo que el programa **ve en pantalla**. Uso personal.

## Programa completo (ventana con menú)
    python main.py          # o doble clic en MacroLab.bat

- **Juegos** (lista de la izquierda): crear, duplicar, renombrar, eliminar, importar y exportar (`.json`, para pasarlos a otro PC).
- **Pestañas:** *Juego* (ventana y notas), *Macros* (grabar, reproducir, punto de inicio, renombrar, eliminar),
  *Autoclick y mantener* (crear, editar, probar), *Reglas (avanzado)* y *Configuración*.
- **Configuración global** (`settings.json`): cuenta atrás, tecla de encendido por defecto, opacidad del overlay,
  abrir siempre como administrador y abrir el overlay como administrador.
- Todo se guarda solo al hacer cada cambio, en la carpeta del programa (`profiles/` y `settings.json`).
  Si el overlay modifica un juego, la ventana lo recarga al volver a ella.
- Desde la ventana, lo que ejecutas (macro o preset) arranca tras la cuenta atrás: pasa a la ventana del juego. F12 detiene.

## Detección del juego e información (pestaña «Información»)
MacroLab mira cada 2 s qué ventana tienes en primer plano. Si es un juego, lo reconoce, abre (o crea) su perfil
y guarda **cómo corre**: resolución, modo (ventana / sin bordes / pantalla completa), Hz del monitor y escala de Windows.

- **Cómo reconoce el juego:** bibliotecas de Steam (lee el `appmanifest` y saca nombre y AppID exactos), Epic, GOG, Riot, EA y Ubisoft.
  Solo en esos casos crea el perfil solo. Cualquier otro programa que no sea del sistema aparece como «sin perfil»
  y lo creas tú con **Crear perfil del juego detectado**. Navegadores, explorador, etc. se ignoran.
- **Probarlo sin abrir la ventana:** `python main.py detect` (cambia a la ventana del juego; se analiza a los 5 s).
- **Si el juego corre como administrador**, Windows no deja leer su proceso: abre MacroLab también como administrador.

**De dónde sale la información** (botón «Actualizar», o sola al detectar un juego con la ficha de más de 7 días):

| Fuente | Qué aporta | Estado |
|---|---|---|
| Steam (API pública de la tienda) | descripción, géneros, requisitos, fecha | sin clave; ~200 peticiones/5 min |
| PCGamingWiki (API pública) | 4K, HDR, ultra-ancho… y enlace a su página con ajustes y archivos de configuración | sin clave |
| Reddit | hilos de «mejores ajustes», rendimiento y mapas | ver abajo |
| Tus foros | cualquier foro con feed RSS/Atom, en Configuración (`https://…?q={query}`) | tú eliges |
| Enlaces a mano | cualquier hilo de cualquier foro, con tipo y nota; ★ Fijar guarda uno de la lista | siempre |

**Reddit, con honestidad:** su API oficial exige aprobación previa desde noviembre de 2025 y ya no acepta solicitudes nuevas,
así que MacroLab **no** la usa. Intenta el RSS público de búsqueda (una petición por acción tuya, sin sondeos de fondo);
**es de mejor esfuerzo y puede dar 403 o dejar de funcionar**. Si falla, usa **Buscar en Reddit** (abre la búsqueda en tu navegador)
y guarda los hilos buenos con **+ Enlace…**. Los hilos se guardan como título, enlace y un extracto corto, siempre con su fuente.

**Mapas:** no se copian imágenes de mapas (tienen derechos de autor). Salen como hilos y enlaces; tú fijas los buenos.

**Lo que NO se puede saber desde fuera:** el preset gráfico dentro del juego (Bajo/Alto/Ultra) ni los FPS reales.
Pantalla completa exclusiva y ventana sin bordes se ven igual desde fuera, por eso se muestran juntas.

**Privacidad y seguridad:**
- Buscar información envía el **nombre del juego** a Steam, PCGamingWiki y tus foros. Se apaga en Configuración (todo lo demás sigue offline).
- «Leer los módulos del juego» (DirectX/Vulkan) viene **apagado**: abre el proceso del juego y algunos antitrampas lo vigilan.
- Lo que llega de internet se trata como texto: se limpia el HTML, se rechaza XML con DOCTYPE/ENTITY y solo se abren enlaces http(s).

## Instalación (Windows)
    pip install -r requirements.txt           # mínima (solo pynput): autoclick, hold, macros, overlay, selector de píxel
    pip install -r requirements-vision.txt    # opcional y pesada: reglas por pantalla (`run`, `snap`)

Si no usas las reglas por pantalla, no necesitas numpy ni OpenCV. Cada comando te avisa si le falta algo.

## Administrador y overlay
Si el juego corre como administrador, Windows ignora las teclas y clics de un programa sin
privilegios. Por eso:

    python main.py overlay mijuego      # pide administrador solo (UAC) y abre el overlay
    python main.py --admin click --cps 15   # --admin sirve con cualquier comando
    overlay_admin.bat                   # doble clic, mismo efecto

El overlay es una ventana sin bordes, siempre al frente, que **no le quita el foco al juego**.
Muestra tus presets (punto verde = encendido), los clics/s con botones − y +, y tus macros
grabadas con ▶. Cada preset tiene su tecla (si dos chocan, se reasigna a una libre).
F10 alterna entre modo ventana (arrastrable desde la cabecera) y clic-a-través (HUD). F12 sale.
Sin perfil, trae dos presets de ejemplo: autoclick izquierdo y mantener clic.
Usa `--no-admin` para abrirlo sin permisos elevados.

## Elegir dónde actúa (selector de píxel)
En el overlay, cada autoclick y cada macro tiene un botón **Punto**. Al pulsarlo, toda la pantalla
(todos los monitores) se cubre con una capa semitransparente con una mira:

- **Clic** o **Enter**: elige ese píxel (las coordenadas aparecen junto a la mira).
- **Flechas**: ajusta de 1 en 1 px (con Shift, de 10 en 10). Si no responden, haz clic en el punto.
- **Clic derecho**: quita el punto. **Esc**: cancela.

Autoclick: hace clic siempre en ese píxel (sin punto, clickea donde esté el cursor).
Macros: el **primer clic** de la macro cae en el píxel elegido y los demás conservan su distancia
(la macro se "despliega" ahí). Sin punto, se reproduce donde se grabó.

**Guardar** (o al cerrar con F12/✕, si hubo cambios) escribe puntos y clics/s en el perfil.
Sin perfil se crea `profiles/overlay.json`; la próxima vez ábrelo con `python main.py overlay overlay`.

Por terminal: `python main.py pick` imprime las coordenadas de un píxel, y
`python main.py play mijuego combo1 --origin 800 450` reproduce la macro desde ese píxel.
Las coordenadas son de pantalla: si mueves la ventana del juego, hay que volver a elegir el punto.

## Autoclick y mantener pulsado
Arrancan **apagadas**: F8 las enciende/apaga (cámbialo con `--hotkey`), F12 sale y suelta todo.

    python main.py click --button left --cps 15            # autoclick a 15 clics/s
    python main.py click --cps 20 --count 100 --at 800 450 # 100 clics en un punto fijo
    python main.py hold w shift                            # mantener W + Shift
    python main.py hold mouse_left                         # mantener clic izquierdo
    python main.py hold space --now                        # encender solo, tras 3 s

Guardarlas como macros del perfil y reutilizarlas:

    python main.py click --cps 15 -p mijuego --save clic_rapido
    python main.py hold w shift -p mijuego --save correr
    python main.py preset mijuego correr
    python main.py list mijuego

Objetivos válidos: letras/números, `shift ctrl alt space enter tab esc up down left right f1..f12`
y `mouse_left mouse_right mouse_middle`.

## Flujo de trabajo con un juego nuevo
1. Crea el perfil: copia `profiles/ejemplo.json` a `profiles/mijuego.json` y pon `window_title`.
2. Calibra: `python main.py snap mijuego vida` guarda `snap_vida.png`; ajusta `[x, y, w, h]` hasta que el recorte sea justo la barra.
3. Graba una macro: `python main.py record mijuego combo1` (F9 termina).
4. Pruébala: `python main.py play mijuego combo1`.
5. Reglas: edita `rules` en el JSON y prueba con `python main.py run mijuego --dry-run`.

F12 = botón de pánico. F11 = pausa.

## Condiciones disponibles
`bar_below` / `bar_above` (barras de vida, maná...), `pixel`, `template` (buscar un icono), `text` (OCR).

## Limitaciones conocidas
- La detección usa APIs de Windows que no pude probar en un Windows real: ejecuta `python main.py detect` primero.
- Las columnas extra de PCGamingWiki (ventana sin bordes, anisotrópico, FPS…) son de mejor esfuerzo: si alguna no existe, se usan solo las confirmadas.
- El overlay solo se ve sobre juegos en modo ventana o ventana sin bordes, no en pantalla completa exclusiva.
- Ser administrador no evita los antitrampas: muchos prohíben macros y overlays externos.
- Algunos juegos ignoran teclas simuladas con pynput (usan DirectInput): siguiente paso, backend de scancodes.
- Los clics se graban en coordenadas absolutas de pantalla, no relativas a la ventana.
- Las macros que se ejecutan desde una regla bloquean el ciclo mientras corren.
- En juegos online con anticheat, las macros pueden causar baneo.
