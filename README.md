# Vidnote

Convierte el enlace de un video en una **nota organizada**, en tu propio computador.

Pegas el enlace (YouTube, Instagram, TikTok, Facebook y otros que entienda [yt-dlp](https://github.com/yt-dlp/yt-dlp)), el programa saca el audio, lo pasa a texto **sin salir de tu equipo** y te deja una nota con los temas clave, lo más importante, datos y cifras, y una categoría. Todo se guarda en archivos Markdown, agrupados por tema, y lo lees en un cuaderno web que se abre en tu navegador.

- **Local y sin cuentas.** No hay registro, ni servidores, ni suscripciones. Tus notas son archivos tuyos.
- **Gratis por defecto.** Sin IA no cuesta nada. La IA por API es opcional y la eliges tú.
- **Se abre desde el celular.** Con un PIN, desde tu Wi-Fi o desde cualquier lugar con Tailscale.
- **Temas visuales y colores a tu gusto.** Cuatro estilos, color de acento y color de fondo.

> Idea y diseño: No one - CAOC. El código se escribió con ayuda de [Claude](https://claude.com) (Anthropic).

---

## Contenido

1. [Cómo funciona](#cómo-funciona)
2. [Instalación](#instalación)
3. [Primer uso](#primer-uso)
4. [Qué puedes hacer](#qué-puedes-hacer)
5. [Segundo plano y bandeja del sistema](#segundo-plano-y-bandeja-del-sistema)
6. [Abrirlo desde el celular](#abrirlo-desde-el-celular)
7. [Apariencia](#apariencia)
8. [IA opcional por API](#ia-opcional-por-api-apagada-por-defecto)
9. [Tarjeta de video NVIDIA (opcional)](#tarjeta-de-video-nvidia-opcional)
10. [Personalizar](#personalizar)
11. [Qué se guarda y aviso legal](#qué-se-guarda-y-aviso-legal)
12. [Seguridad y privacidad](#seguridad-y-privacidad)
13. [Problemas frecuentes](#problemas-frecuentes)
14. [Límites conocidos](#límites-conocidos)
15. [Estructura del proyecto](#estructura-del-proyecto)
16. [Licencia](#licencia)

---

## Cómo funciona

| Paso | Qué hace | Con qué |
|---|---|---|
| 1 | Descarga **solo el audio** (calidad baja, la mínima útil) | yt-dlp |
| 2 | Pasa el audio a texto, en tu equipo | faster-whisper |
| 3 | Saca temas clave y las frases más importantes | YAKE + reglas propias |
| 4 | Asigna una categoría por palabras clave (las editas tú) | `categorias.json` |
| 5 | *(Opcional)* Pide notas más pulidas a una IA | API compatible con OpenAI |
| 6 | Guarda la nota y actualiza el índice | Markdown |

> **Sin IA, la nota no está reescrita.** Es un resumen «recortado» (las frases más importantes del propio video) más palabras clave. Sirve para ubicar y reencontrar un video. Si quieres notas más pulidas, mira la sección de IA opcional.

Cada nota incluye: título, enlace original, autor, plataforma, duración, idioma, categoría, resumen, puntos clave, datos y cifras, y la transcripción completa.

---

## Instalación

**Requisitos:** unos 2 GB libres (sobre todo por el modelo de voz). El instalador revisa Python por ti; si no lo tienes, intenta instalarlo con `winget`.

**Windows** (abre PowerShell y pega esta línea):

```powershell
irm https://raw.githubusercontent.com/caospina2011-del/vidnote/main/install.ps1 | iex
```

**Mac / Linux** (terminal):

```bash
curl -fsSL https://raw.githubusercontent.com/caospina2011-del/vidnote/main/install.sh | bash
```

Instala el programa con [pipx](https://pipx.pypa.io) (aislado, sin tocar el resto de tu Python), crea el acceso directo **Vidnote** en el menú Inicio y el Escritorio, y abre el cuaderno. Tarda unos minutos la primera vez.

- **Abrirlo después:** acceso directo *Vidnote*, o escribe `vidnote` en una terminal.
- **Actualizar:** vuelve a pegar la misma línea.
- **Desinstalar:** `pipx uninstall vidnote`. Tus notas no se borran.
- **Desde el código** (para desarrollar): descarga el repo y ejecuta `pip install .` o `python vidnote.py --web`.

Mac y Linux están menos probados que Windows.

**Dónde queda todo**

| Qué | Instalado con el instalador | Ejecutado desde el código descargado |
|---|---|---|
| Tus notas | carpeta `Vidnote` dentro de tu carpeta personal | `cuaderno/` junto al programa |
| Ajustes, cola y registro | `%LOCALAPPDATA%\Vidnote` (Windows), `~/Library/Application Support/Vidnote` (Mac), `~/.local/share/vidnote` (Linux) | junto al programa |

> La primera transcripción descarga el modelo de voz (cientos de MB, una sola vez). Es normal que tarde.

---

## Primer uso

1. Abre `http://localhost:5055` (se abre solo la primera vez).
2. Pulsa **+ Agregar videos** y pega uno o varios enlaces, uno por línea.
3. Pulsa **Procesar**. Ves el avance de cada uno («Descargando…», «Transcribiendo 40 %…»). Puedes cerrar la ventana y el trabajo sigue.
4. Cuando termine, la nota aparece en el cuaderno, agrupada por tema.

Se procesan **de a un video**, en orden. Si cierras el programa con videos en cola, retoma donde quedó al volver a abrirlo.

---

## Qué puedes hacer

- **Cuaderno:** tarjetas agrupadas por tema, mes, fuente, palabra clave o autor. Filtros por tema, orden, vista de tarjetas o lista, y un buscador sobre todo el texto.
- **Cada nota:** léela, edítala, muévela de tema, descárgala (.md), imprímela o guárdala como PDF, o elimínala. Con IA configurada, el botón **Generar notas con IA** crea o rehace las notas pulidas.
- **Temas:** edita las palabras que asocian cada categoría y pulsa **Guardar y reclasificar** (no toca las notas que moviste a mano).
- **Exportar:** todo el cuaderno en un `.zip` de Markdown, o en un solo `.md`.
- **Terminal (opcional):**
  - `vidnote "https://..."` procesa un enlace.
  - `vidnote --archivo enlaces.txt` procesa una lista (un enlace por línea).

Las notas quedan en la carpeta `Vidnote` (una subcarpeta por tema, con un `INDICE.md`). Se abren en cualquier editor, Obsidian o Notion.

**Categorías incluidas (18):** Tecnología, Finanzas y negocios, Salud y bienestar, Cocina, Educación y aprendizaje, Productividad, Viajes y lugares, Hogar y bricolaje, Motor y vehículos, Entretenimiento, Moda y estilo, Belleza y cuidado personal, Mascotas y animales, Deportes, Arte y diseño, Familia y crianza, Noticias y actualidad, y Compras y ofertas. Las editas tú, y puedes agregar más.

---

## Segundo plano y bandeja del sistema

El acceso directo (o `vidnote`) arranca el cuaderno **sin ventana**. En la bandeja (junto al reloj) hay un icono con:

| Opción | Qué hace |
|---|---|
| Abrir cuaderno | Abre la página en el navegador |
| Ver registro | Muestra `cuaderno.log` (útil si algo falla) |
| Reiniciar | Cierra y vuelve a abrir el programa (espera a que termine el video en curso) |
| Salir | Cierra el programa por completo |

- **Iniciar con el equipo:** en *Ajustes › Sistema* puedes activarlo (apagado por defecto).
- **Con ventana, para depurar:** `vidnote --web`.
- Solo se abre **una copia** a la vez: si ya está corriendo, solo abre el navegador.

---

## Abrirlo desde el celular

Por defecto solo abre en el PC donde corre. Para usarlo desde otro dispositivo:

1. *Ajustes › Acceso:* pon un **PIN** (4 a 40 caracteres).
2. En *Quién puede abrirlo* elige **Otros equipos de mi Wi-Fi** y guarda. El programa se reinicia solo.
3. Debajo del selector aparece la dirección para el celular, por ejemplo `http://192.168.1.25:5055`.
4. Ábrela en el celular, conectado a la misma red.

**Con Tailscale (recomendado):** si tienes [Tailscale](https://tailscale.com) en el PC y en el celular, *Ajustes* también muestra una dirección `http://100.x.x.x:5055` que funciona desde cualquier lugar y viaja **cifrada**, así que el PIN no queda expuesto.

**Si no abre desde el celular:**

- Windows suele bloquear la conexión entrante. En una consola de PowerShell **como administrador**, esta regla abre solo el puerto del cuaderno y solo para direcciones de Tailscale:

  ```powershell
  New-NetFirewallRule -DisplayName "Vidnote (solo Tailscale)" -Direction Inbound -Protocol TCP -LocalPort 5055 -RemoteAddress 100.64.0.0/10 -Action Allow -Profile Any
  ```

  Para Wi-Fi normal, cambia `-RemoteAddress 100.64.0.0/10` por `-RemoteAddress LocalSubnet`.
- Si alguna vez rechazaste la ventana del firewall para Python, Windows creó una **regla de bloqueo** que gana sobre cualquier regla de permitir. Revísala en *Firewall de Windows con seguridad avanzada › Reglas de entrada* y desactiva las de `python.exe` / `pythonw.exe` bloqueadas.
- Escribe el `http://` completo (no `https`).

---

## Apariencia

En *Ajustes › Apariencia*:

| Tema | Estilo |
|---|---|
| Cyberpunk con líneas | Neón con rejilla y líneas finas (el de fábrica) |
| Cyberpunk nítido | El mismo estilo, sin líneas |
| Sobrio oscuro | Oscuro y discreto |
| Sobrio claro | Claro |

- **Color de acento:** botones, bordes y títulos, con selector de color.
- **Color de fondo:** fondo, paneles y tarjetas. Si eliges un fondo claro, el texto se vuelve oscuro solo para que se lea. Con `#1c1f21` obtienes un gris carbón.
- **Efectos:** brillos, rejilla y esquinas cortadas (se pueden apagar).
- Se guarda al instante. **Color del tema** devuelve el valor original.

---

## IA opcional por API (apagada por defecto)

En *Ajustes › IA por API*:

1. **Estado:** *Encendida*.
2. **Servicio:** elige de la lista. Ya vienen cargados: Gemini, OpenAI, Claude, OpenRouter, Groq, Mistral, DeepSeek, xAI (Grok), Together AI, Fireworks AI, Cerebras, SambaNova, NVIDIA NIM, DeepInfra, Hugging Face, Ollama y LM Studio. Con **Otro** escribes la dirección de cualquier servicio compatible con la API de OpenAI.
3. **Clave:** pégala (se explica abajo cómo se guarda).
4. Pulsa **Probar conexión**: el cuaderno carga los modelos disponibles y elige uno razonable (rápido y económico). Puedes cambiarlo en la lista.

Con la IA encendida, cada nota nueva incluye una sección **Notas con IA**.

- **Título:** la IA puede reformular el título de la nota; el original queda anotado dentro de la nota. Se puede desactivar.
- **Idioma de las notas:** igual que el video, español, inglés, portugués, francés, alemán o italiano. La transcripción completa siempre queda en el idioma original. Sin IA, las notas salen en el idioma del video.
- **Instrucciones:** en *Editar instrucciones de la IA* cambias el prompt (`prompt_ia.txt`). Por defecto es genérico: ordena y extrae lo relevante de cualquier tipo de video (recetas, tutoriales, repositorios, ropa, finanzas…) y descarta el ruido.
- **Privacidad:** con un servicio externo, **la transcripción (y el título y la descripción del video) se envía a ese servicio**. Con **Ollama** o **LM Studio** (en tu PC) no sale nada de tu equipo.
- **La clave** se guarda solo en `config.local.json` (que no se sube a GitHub) o en la variable de entorno `VIDNOTE_API_KEY`. Nunca se vuelve a mostrar en pantalla.
- Si la IA falla, la nota se guarda igual sin ella.
- La mayoría de los servicios tienen un nivel gratuito con límites, pero cada uno tiene sus propias condiciones (algunos pueden usar tus textos para entrenar). Revísalas.
- **Claude:** la conexión usa la capa de compatibilidad con OpenAI de Anthropic, que ellos describen como pensada para pruebas y comparaciones, no para producción. Necesitas una clave de la consola de desarrolladores, no de la suscripción de chat.

---

## Tarjeta de video NVIDIA (opcional)

Por defecto el cuaderno transcribe con el **procesador**: es más lento, pero funciona en cualquier equipo y no toca la tarjeta de video. Con una tarjeta NVIDIA puede ir bastante más rápido, pero **solo se usa si tú lo eliges**, porque un controlador inestable puede causar fallos del equipo (pantalla azul).

Para activarla:

1. Ejecuta una vez `vidnote --instalar-gpu` (instala las librerías de NVIDIA, cerca de 1.2 GB).
2. En *Ajustes › Equipo que transcribe* elige **Tarjeta NVIDIA**.
3. Pulsa **Probar la tarjeta ahora** (hace una prueba corta real).
4. Guarda.

Si algo falla, el cuaderno usa el procesador en ese video y reintenta la tarjeta en el siguiente. Si tu equipo se vuelve inestable, vuelve a «Procesador» y actualiza el controlador de NVIDIA.

---

## Personalizar

- **Categorías:** botón *Temas* de la interfaz, o editando `categorias.json` (copia personal en la carpeta de ajustes). Cada categoría es una lista de palabras; una raíz corta como `invert` reconoce *invertir*, *inversión*, *inversionista*. El título cuenta doble y se necesitan al menos 2 coincidencias.
- **Calidad de transcripción:** `tiny`, `base`, `small` (por defecto), `medium` o `large-v3`. Más grande = más exacto y más lento.
- **Idioma del audio:** `auto` lo detecta; o `es`, `en`, etc.
- **Instagram o Facebook que piden sesión:** en *Ajustes › Sesión de navegador* elige tu navegador para que yt-dlp use esa sesión.

Tus ajustes personales van en `config.local.json` (no se sube a GitHub; solo pones lo que cambias). Los valores de fábrica están en `vidnote/datos/config.json`:

| Clave | Qué controla | De fábrica |
|---|---|---|
| `idioma` | Idioma del audio | `auto` |
| `modelo_whisper` | Calidad de la transcripción | `small` |
| `dispositivo` | `cpu` o `cuda` (NVIDIA) | `cpu` |
| `carpeta_cuaderno` | Dónde se guardan las notas | `cuaderno` |
| `cookies_navegador` | Sesión del navegador para yt-dlp | vacío |
| `guardar_audio` | Guardar el audio junto a la nota | `false` |
| `acceso` | `solo_pc` o `red_local` | `solo_pc` |
| `puerto` | Puerto del cuaderno | `5055` |
| `tema`, `acento`, `fondo`, `efectos` | Apariencia | tema cyberpunk con líneas |
| `ia` | Servicio, modelo, idioma de las notas, renombrar título | apagada |

---

## Qué se guarda y aviso legal

- **Por defecto no se guarda ni el video ni el audio.** Solo se descarga el audio, a una carpeta temporal que se borra al terminar. Lo que queda es la nota: enlace, resumen, puntos clave y transcripción (solo texto).
- En *Ajustes › Transcripción* puedes activar **«Guardar también el audio»**. Queda junto a la nota, solo en tu equipo, y no se incluye al exportar el cuaderno. El cuaderno **nunca** guarda videos.
- El contenido de los videos pertenece a sus autores y está protegido por derechos de autor. Las plataformas (YouTube, Instagram, TikTok, Facebook…) tienen sus propias condiciones de uso, que suelen limitar la descarga. Esta herramienta es para **uso personal**: consultar y tomar notas de contenido al que ya tienes acceso. **No compartas ni publiques** los audios ni las transcripciones de terceros.
- Quien usa la herramienta es responsable de cumplir la ley y los términos de cada plataforma. Este proyecto se entrega «tal cual», sin garantías, y **no es asesoría legal**.

---

## Seguridad y privacidad

| Qué | Cómo está |
|---|---|
| Datos | Todo queda en tu equipo. No hay cuentas ni servidor propio |
| Salida a internet | Solo la descarga del audio y, si la activas, la IA |
| Acceso | Por defecto solo desde el mismo PC. Por red exige PIN |
| PIN | 4 a 40 caracteres; tras 5 intentos fallidos, bloqueo de 60 segundos |
| Dirección permitida | Solo responde a su propia dirección (localhost, tu IP, Tailscale). Protege contra páginas maliciosas que intenten hablarle a tu PC (*DNS rebinding*) |
| Acciones | Las que cambian algo exigen una cabecera interna (evita ataques desde otras páginas) |
| Contenido | Las notas se muestran escapadas; no se cargan imágenes externas |
| Clave de IA | Solo en `config.local.json`, nunca se muestra |

**Importante:** el PIN viaja sin cifrar (HTTP) por tu Wi-Fi: úsalo solo en una red de confianza, o usa Tailscale, que cifra el tráfico. No expongas el puerto a internet.

---

## Problemas frecuentes

| Problema | Qué hacer |
|---|---|
| «La IA no respondió» o error al probar la conexión | Revisa que la clave sea del mismo servicio que elegiste. El mensaje de error dice qué respondió el servicio |
| Un enlace de Instagram o Facebook falla | Elige tu navegador en *Ajustes › Sesión de navegador*. Los videos privados pueden no funcionar |
| «No video found» en un enlace compartido de Facebook | Abre el enlace en el navegador y copia la dirección final del video |
| Threads no funciona | yt-dlp no lo soporta por ahora |
| «Tu tarjeta NVIDIA no está lista» | Elige «Procesador» en Ajustes, o ejecuta `vidnote --instalar-gpu` |
| Cambié el acceso y no carga desde el celular | Mira [Abrirlo desde el celular](#abrirlo-desde-el-celular) (firewall) |
| No sé qué pasó | Bandeja › *Ver registro*, o abre `vidnote --web` en una terminal |
| El video es solo música | No hay voz que transcribir y el programa lo avisa |

---

## Límites conocidos

- Instagram y Facebook a veces bloquean descargas o piden sesión.
- Sin IA, las notas son un recorte del propio video, no un resumen reescrito. Las palabras clave automáticas son una ayuda, no un resumen perfecto.
- La categoría se asigna por palabras clave; algunas notas pueden quedar en «Sin categoría» y las mueves a mano.
- Probado principalmente en Windows 11. Mac y Linux se incluyen pero están menos probados.
- Los servicios de IA cambian sus modelos y direcciones con frecuencia; si uno deja de funcionar, usa **Otro** y escribe la dirección actual.

---

## Estructura del proyecto

```
vidnote/
├── install.ps1 / install.sh     Instaladores de una línea
├── pyproject.toml               Paquete (pipx / pip)
├── vidnote.py                   Atajo para ejecutar desde el código
├── requirements.txt             Dependencias
└── vidnote/
    ├── datos/                   Valores de fábrica: config.json, categorias.json, prompt_ia.txt
    ├── web.py                   Servidor, seguridad y API
    ├── static/app.html          La interfaz (una sola página)
    ├── descarga.py              Descarga del audio (yt-dlp)
    ├── transcripcion.py         Audio a texto (faster-whisper)
    ├── notas.py                 Temas clave y resumen
    ├── categorias.py            Clasificación por palabras clave
    ├── ia.py                    IA por API (opcional)
    ├── pipeline.py              Une todos los pasos
    ├── vidnote.py               Guardado de notas e índice
    ├── sistema.py               Segundo plano, reinicio y arranque con el equipo
    └── bandeja.py               Icono de la bandeja
```

Se crean al usarlo, fuera del repositorio: tus notas, `config.local.json` (tus ajustes), `estado.json` (cola de videos), `cuaderno.log` y `trabajo/` (temporal).

---

## Licencia

MIT para este código. Las librerías que usa (yt-dlp, faster-whisper, YAKE, Flask, Waitress, Markdown, pystray, Pillow) conservan cada una su propia licencia.
