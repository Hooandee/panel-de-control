# Panel de Control

**Español** · [English](README.en.md)

<p align="center">
  <a href="https://github.com/Hooandee/panel-de-control/releases/latest"><img src="https://img.shields.io/github/v/release/Hooandee/panel-de-control?label=%C3%BAltima%20versi%C3%B3n&color=blue" alt="Última versión"></a>
  <a href="https://github.com/Hooandee/panel-de-control/releases"><img src="https://img.shields.io/github/downloads/Hooandee/panel-de-control/total?label=descargas&color=brightgreen" alt="Descargas"></a>
</p>

<p align="center">
  <a href="https://ko-fi.com/hooandee"><img src="https://img.shields.io/badge/Ko--fi-Inv%C3%ADtame%20un%20caf%C3%A9-FF5E5B?style=for-the-badge&logo=ko-fi&logoColor=white" alt="Ko-fi"></a>
  <a href="https://www.patreon.com/hooandee"><img src="https://img.shields.io/badge/Patreon-Ap%C3%B3yame-FF424D?style=for-the-badge&logo=patreon&logoColor=white" alt="Patreon"></a>
  <a href="https://www.youtube.com/channel/UCDsSJByXklp6xc_WwQJI7Lw/join"><img src="https://img.shields.io/badge/YouTube-Hazte%20miembro-FF0000?style=for-the-badge&logo=youtube&logoColor=white" alt="YouTube"></a>
  <a href="https://discord.gg/x2ZNARy"><img src="https://img.shields.io/badge/Discord-%C3%9Anete-5865F2?style=for-the-badge&logo=discord&logoColor=white" alt="Discord"></a>
  <a href="https://linktr.ee/hooandee"><img src="https://img.shields.io/badge/Todos%20mis%20enlaces-Linktree-43E660?style=for-the-badge&logo=linktree&logoColor=white" alt="Linktree"></a>
</p>

<h3 align="center">El centro de control que le faltaba a tu Handheld PC.</h3>

Panel de Control vive en el menú rápido de Steam y lo controla todo desde ahí: potencia,
ventiladores, batería, pantalla, sonido, HUD, opciones de lanzamiento y temas que cambian por
completo el aspecto de Steam. Todo sin salir del juego ni tocar la terminal.

Lo hago yo, Hooandee, y cada cosa la pruebo en mis propias máquinas. Panel no se inventa datos.
Si tu equipo no deja leer o cambiar algo, simplemente no aparece, y los números que ves son los
reales.

Funciona con [Decky Loader](https://decky.xyz/) y está en español, inglés, italiano, alemán,
portugués de Brasil y francés.

## 🎬 Guías en vídeo

| [![Panel de Control a fondo](https://img.youtube.com/vi/sDpXFTxG7NQ/hqdefault.jpg)](https://youtu.be/sDpXFTxG7NQ) | [![Cómo instalar temas](https://img.youtube.com/vi/aENDY4BFcRE/hqdefault.jpg)](https://youtu.be/aENDY4BFcRE) | [![Panel en ARM con Armada](https://img.youtube.com/vi/1BHufGK6nbo/hqdefault.jpg)](https://youtu.be/1BHufGK6nbo) | [![Tele, música y fondos con Ambiente](https://img.youtube.com/vi/tSKquRbJgeg/hqdefault.jpg)](https://youtu.be/tSKquRbJgeg) |
|:---:|:---:|:---:|:---:|
| **El plugin a fondo** | **Cómo instalar temas** | **Panel en ARM con Armada** | **Tele, música y fondos** |

## Qué hace

En el menú principal, las tarjetas conservan las esquinas redondeadas al pasar de una sección a otra.

⚡ **Potencia.** El TDP con el rango real de tu equipo, presets a tu gusto y un perfil distinto
para cada juego. El Auto-TDP sube o baja los vatios según lo que pida el juego, así tienes los FPS
que necesitas sin gastar batería de más. Con TDP manual y una APU compatible, abre Boost para ver
el pico medido en la partida y el límite sostenido que había en ese momento.
En OneXFly F1 Pro, si RyzenAdj no puede leer los límites al arrancar, Auto-TDP usa el
consumo medido cuando Panel identifica una única fuente de potencia de la APU.
Recién instalado, Panel de Control deja la potencia como está hasta que eliges un valor. Si otro plugin también
gestiona el TDP, te pregunta quién se encarga: puede desactivar el otro o dejar de tocar la
potencia. Al final de Potencia tienes siempre el botón para no controlar el TDP con Panel de Control; el resto
sigue funcionando igual.
Potencia y Ventiladores tienen una pestaña para **Batería**, otra para **Cargador** y otra para cuando la batería baje
del porcentaje que elijas. Cada una guarda su TDP, límite de FPS, CPU, GPU y curva, para todos los juegos o solo para el que
tienes abierto. Al enchufar, desenchufar o llegar a ese porcentaje, Panel cambia solo. En Cargador, **BOOST** da el máximo del
equipo mientras está enchufado. Junto al menú ves qué valores usa cada pestaña y cuáles son solo de ese juego.
El límite de FPS usa el de Steam, y puedes devolvérselo como estaba.

🌀 **Ventiladores.** Temperaturas y RPM en directo, y curvas que dibujas con el dedo. Con el uso
aprende cómo se calienta cada juego y te propone una curva pensada para él.
En ventiladores que solo ofrecen porcentaje, se muestra ese dato en lugar de RPM.
En modo portátil, si Panel distingue la APU de una eGPU AMD con ventilador propio,
usa los sensores de la portátil para el monitor y la curva.
En la Legion Go original, si el ventilador sigue a 8500–10 000 RPM durante al menos un minuto con la
APU fría y la curva al 50 % o menos, Panel devuelve el control al firmware.
En Steam Deck, Panel comprueba que el ventilador gire tras reiniciarlo si la curva pide
al menos 3000 RPM o la APU alcanza 85 °C. Si sigue a cero, devuelve el control al sistema.
La curva personalizada de cada perfil se conserva al cambiar de modo y se recupera al volver a Personalizado.
Al arrastrar un punto solo se mueve ese punto. Si hay varios superpuestos en la esquina
superior derecha, arrástralos hacia la izquierda de uno en uno.

🎨 **Pantalla.** Colores de un toque (Nativo, Cine, Vivo, Cómodo) o ajuste fino si te gusta
trastear, aspecto OLED para pantallas LCD, modo nocturno con horario y HDR donde el panel lo
permite. Si Panel activa el HDR para un juego y confirma el cambio, al salir vuelve a SDR
cuando el perfil global lo pide.

🎧 **Sonido.** Un ecualizador de verdad para todo el sistema, con presets, diez bandas, curvas
separadas para altavoz y auriculares, realce de graves y nivelado de volumen. En salidas
multicanal, conserva los niveles relativos al activar y desactivar el ecualizador.

🔋 **Sistema.** Salud de la batería y límite de carga, CPU, frecuencia de la GPU, brillo y volumen
exactos, y un Modo Descarga para dejar el equipo bajando juegos gastando lo mínimo, con la
pantalla apagada hasta que lo tocas. Si ajustas el brillo en Panel al despertar, el Modo
Descarga recuerda el nuevo nivel durante esa sesión. Si Steam ofrece brillo adaptativo, puedes
desactivarlo junto al control de brillo para conservar el nivel manual al reiniciar.
Si un dispositivo Snapdragon deja de ofrecer el límite de carga tras dos intentos sin confirmar,
Panel te avisa y permite borrar la preferencia guardada.

📊 **HUD.** Elige entre MangoHud o el HUD propio del panel, con 11 plantillas, 34 estilos y un editor
completo con mando: qué métricas salen, dónde, con qué forma y colores, probado sobre tus propias
capturas de Steam. En MangoHud puedes elegir por separado el color de la etiqueta «FPS» y el de la cifra.
Para ver solo dos cifras, añade FPS y elige una temperatura de CPU, GPU o batería
en **Añadir → Temperaturas**. Cada temperatura depende del sensor de tu dispositivo y se puede
mostrar sin el porcentaje de carga. **Autonomía** reúne porcentaje, tiempo restante y potencia de batería;
**Sesión** muestra la hora, la duración de la partida y el total jugado. La píldora compacta de batería
cambia la autonomía por el estado al cargar. Desde el editor puedes añadir FPS/W (solo en descarga)
y el margen respecto a 30, 40 o 60 FPS: un valor negativo indica que el último fotograma llegó tarde.
En **Fondo de prueba**, elige Automático, Escena oscura o Escena clara en la primera fila, o usa una captura o una imagen de la biblioteca.
En **HUD v2 → Atajo del HUD**, pulsa y suelta uno o varios botones del mando o teclas para alternar el
HUD activo sin abrir el menú. El atajo sirve para todos los juegos y cada partida empieza con el
HUD visible si está activado. Elige una combinación que el juego y Steam no utilicen.
El HUD v2 se oculta mientras Steam te pide confirmar la salida del juego.

🚀 **Parámetros.** Las opciones de lanzamiento de cada juego convertidas en interruptores con su
explicación. FSR4, HDR, escalado y compañía, pero solo lo que tu versión de Proton soporta.
En la biblioteca de Steam, abre el menú de un juego para acceder directamente a **Parámetros de lanzamiento** o **Escaladores**.
Si ves dos HUD, puedes quitar MangoHud de los parámetros de ese juego y volver a abrirlo.

En SteamOS, la ficha indica la versión de Proton probada con tu compilación del juego. Si está instalada y Steam elige Proton automáticamente, puedes seleccionarla desde Panel. **Volver al Proton automático** sigue disponible aunque el juego se actualice.

🎮 **Escaladores.** Elige un juego instalado para configurar su escalado y la generación de frames.
Activa el mod con el juego cerrado. En Decky, Panel de Control descarga los paquetes compatibles de Steam Deck Base y GitHub, comprueba los archivos e instala la edición de Steam. Si la página requiere tu intervención, pulsa **Descargar** y guarda el archivo en Descargas sin descomprimirlo. La instalación continúa automáticamente. También puedes elegir un archivo que ya tengas. Al desactivar Eclipse se recuperan los originales, respetando las actualizaciones de Steam.
Una estrella marca el modo y el modelo probados para ese juego y equipo, aunque elijas otros. Por ejemplo, en Steam Deck LCD marca OptiScaler en Deep Rock Galactic y DLL en Resident Evil Requiem.
Cuando aplica, la ficha indica qué elegir en el juego justo encima de Activar.
En Linux, «Añadir un mod» permite elegir una DLL suelta o un archivo ZIP, 7z o RAR para ese juego.
Si el 7-Zip del sistema no admite RAR5, Panel usa `bsdtar` cuando está disponible para leer los mods locales.
En Linux, «Mods externos» muestra en la ficha lo que hay en el juego y no instaló Panel de Control, como Luma, ReShade u OptiScaler. **Quitar** guarda una copia y **Volver a poner** la recupera. Los archivos sin identificar solo se muestran. Si el juego usa el OptiScaler de Panel de Control, quítalo antes.
Si el juego estaba abierto al terminar la descarga de Eclipse, ciérralo y pulsa **Reintentar**. Si el archivo cambió, vuelve a elegirlo.
La píldora distingue el perfil configurado del escalador que confirma el registro. La versión aparece
cuando OptiScaler registra su inicialización o confirma la creación del contexto DX12 del controlador.
Si el registro omite la variante, consulta la marca de agua de OptiScaler para identificar FSR4-i8
(INT8), FSR4-i8-2 (INT8 RDNA2), FSR4L-i8 (INT8 Lite) o FSR3.
En juegos DirectX 12 compatibles con DLSS Frame Generation, puedes elegir HelixSR-FG ×2 junto a Apex ANR. Activa DLSS Frame Generation dentro del juego.

En Linux x86-64 puedes elegir Mako 5.9, **Lossless Scaling 4** (el modelo LSFG 4 con lsfg-vk y tu copia de Lossless Scaling), Mako 4.6 Lossless o Lossless Scaling 3.1. Las tres opciones de Lossless Scaling usan su versión `lsfg-vk` de Steam: Panel la pone si hace falta, espera la descarga y pasa a lsfg-vk los juegos que tenían Lossless Scaling 4 con Mako. Mako 5.9 usa su propio modelo y no depende de Lossless Scaling. El HUD puede mostrar el generador, su multiplicador y los FPS base del juego.
[Notas de OptiScaler 0.9.5](https://github.com/optiscaler/OptiScaler/releases/tag/v0.9.5)
En Linux, los perfiles compatibles con un plan Vulkan ofrecen Vulkan nativo en Avanzado. Es un
ajuste experimental que usa el controlador Vulkan disponible. Al apagarlo recuperas el puente D3D12.
Si las opciones de lanzamiento ya activan FSR 4 o generación de frames de GE-Proton, Panel conserva
esos ajustes hasta que confirmes un reemplazo. Retirar el escalador recupera los valores que Panel
sustituyó, siempre que no los hayas editado después.
La lista también reconoce juegos instalados en otras bibliotecas de Steam.
Si en Linux no se encuentra la carpeta del juego, usa «Elegir .exe a mano» y selecciona su ejecutable dentro de la biblioteca de Steam.
En una pantalla HDR, los juegos conservan su HDR con cualquier generador de frames. Si prefieres SDR, apaga «HDR» en la ficha del juego.
Si falta parte de la instalación de Lossless Scaling, «Reparar» conserva el perfil del juego.
Panel usa su propia copia de Lossless Scaling y no toca la configuración de otras herramientas. También funciona con juegos de Heroic y Lutris. Si otra herramienta cambia las opciones de lanzamiento, Panel las repone al abrir la ficha del juego.

En Steam con Proton x86-64, Panel prepara Monster Hunter: World y Digimon Story Time Stranger para FSR 4.1.2 en las versiones compatibles. En Digimon, cambia la calidad con **Inicio → DigimonDLSS → Mode**. En Elden Ring, importa el archivo de [ERSS 6.2.0](https://www.patreon.com/huutaiii/posts/erss-v6-free-for-125972766) para usar FSR y generación de frames sin conexión. Abre sus ajustes con **F1**.

**Resident Evil 4 Remake en Windows**. Con el juego cerrado, selecciona el ZIP de [UpscalerBasePlugin 1.1.2](https://www.nexusmods.com/site/mods/502?tab=files&file_id=2293) en la ficha antes de activar el escalador. Desactiva FSR 2 en el juego. Para cambiar la calidad, cierra el juego, elige el ajuste en Panel y vuelve a abrirlo.

**GTA IV: The Complete Edition en Proton**. En la versión 14009960, activa DLSS-IV en Escaladores. Panel de Control instala DLSS-IV 1.3.0 y FusionFix 5.1.2 con FSR y Vulkan. No instales otra copia encima. Mantén desactivado el antialiasing de FusionFix. Mako es opcional.

**MHGU Recomp en Proton**. Añade `mhgurecomp.exe` de la versión de Windows como juego no de Steam, ejecútalo con Proton y activa FSR 4.1.2 en su ficha. Panel de Control descarga el [módulo de FSR 4](https://github.com/Huss3A/mhgurecomp-fsr4-module) y le indica la GPU a FSR 4. La versión de Linux no admite FSR 4. En la misma ficha puedes instalar el Pack HD de PixelCover (texturas e interfaz HD): se abre su página, lo descargas y Panel lo pone en la carpeta `mods` del recomp sin ejecutar su instalador.

**Sparking! ZERO en Proton y Windows**. En la versión 26908194, desactiva otros inyectores y descarga el [ZIP principal de DBSZ Upscaler 1.4.0](https://www.nexusmods.com/dragonballsparkingzero/mods/1551?tab=files&file_id=3903) desde su ficha. El mod empieza con FSR 4 INT8. Para activar también la generación de frames, usa **F5 → Enable Frame Generation**.

Para ambos juegos, Panel de Control añade los parámetros necesarios en Steam y retira solo los que añadió al desactivar el mod. Si ya tenías el mod instalado desde Escaladores, abre su ficha con el juego cerrado.

**Rogue Trader en Proton**. Arranca el juego una vez y ciérralo. En la versión 27392449, activa EnhancedGraphics 2.2. Panel de Control descarga el mod y la DLL de NVIDIA y prepara el escalador seleccionado. El prefijo debe estar en la biblioteca del juego. Puedes cambiar la calidad en **Ctrl+F10 → EnhancedGraphics → DLSS**. El escalador y el mod se desactivan por separado.

En Radeon RX 9000, Panel da prioridad a FSR 4.1.2 FP8. Si falla, puedes elegir INT8. Para usar **DittoSR 0.7.1**, selecciona su entrada de OptiScaler. Panel espera a que DittoSR confirme que procesó un fotograma antes de marcarlo como activo.

Con Mako 5.5 en Linux puedes elegir por juego Vibrancia, Claridad, Sepia o Blanco y negro. Cierra el juego antes de cambiar los efectos.

En Linux, si otro programa ya tiene una configuración de Mako para el juego, Panel de Control guarda la suya por separado. En Windows, si eliges un ejecutable de otra carpeta, Panel de Control comprueba la nueva instalación de OptiScaler antes de retirar la anterior. En modo DLL, la elección conserva las bibliotecas ya instaladas.

Con XeFG en Linux, la vista en partida muestra el límite que comunica el motor cuando es inferior al multiplicador elegido. Killer Instinct para Windows conserva su FSR 2 integrado. Panel de Control deja la selección de un reemplazo en modo manual. El diagnóstico indica cuándo el juego rechaza texturas o no entrega vectores de movimiento.

🧹 **Limpieza.** Descubre cuánto ocupan la Shader Cache y los prefijos de tus juegos y recupera
espacio en un momento.

🌄 **Ambiente.** Tus propios fondos en Inicio y un reproductor de música, radio, YouTube, Twitch y
tele que sigue sonando mientras juegas. Más abajo te lo cuento.

✨ **Temas.** Cambia la cara de Steam por completo con temas que se instalan y se actualizan desde
el propio Panel. La ficha de Cromo muestra el carrusel de carátulas y los atajos para jugar y ver
los detalles de cada juego. Los que están en acceso anticipado salen con la etiqueta Early y se instalan
desde su zip. Los temas compatibles pueden mostrar tu modelo de portátil en pantalla.
En los ajustes de los temas compatibles, **Detalles del juego** agrupa los datos que puedes mostrar en la ficha.
Si las carátulas de Cromo cambian sin deslizarse o Duo no anima los menús o la pantalla de carga, abre el escudo de Temas para comprobar si Steam detecta movimiento reducido.
Panel evita una pantalla negra al volver al menú rápido tras activar Duo con Decky. Con Duo 0.9.0 también conserva Inicio mientras aplica los cambios de aspecto.

🎮 **Mandos (beta).** Remapeo con Handheld Daemon e InputPlumber. En Steam Deck con
InputPlumber instalado pero inactivo, puedes añadir capturas o teclas a L4, L5, R4 y R5
para todos los juegos o para uno solo. Si Steam Input ya usa ese botón, pueden ejecutarse ambas acciones.
En Zotac Zone, Panel también reconoce la paleta izquierda a partir del mapa de teclas de InputPlumber 0.78.0 y 0.79.0.
En Legion Go 2 con SteamOS, si InputPlumber pierde el mando al arrancar y agota sus reintentos,
Panel puede reiniciar el servicio una vez en modo mando, sin juegos abiertos.

🟪 **Accesorios.** Si llevas la carcasa JSAUX PIXEL en la Steam Machine, Panel la controla sin
instalar nada más: relojes, arte animado, la carátula y los datos del juego al que estás jugando,
el tiempo de tu ciudad, una mascota que reacciona a lo que haces y un modo dibujo para crear y
animar lo tuyo con el mando. Las animaciones corren solas en la pantalla, así que su memoria
apenas se toca. Experimental.

🧩 **A tu manera.** Ordena y oculta pestañas, crea tus propias vistas y elige el color de acento.
Todo se maneja con el mando, y las actualizaciones llegan solas al menú rápido.

## 📺 Ambiente

Pon de fondo en Inicio tus fotos, tus vídeos o el arte de tus juegos, y al pasar por un juego deja
que suene su banda sonora o se vea su tráiler, y elige cuál de los dos manda. Si no se leen bien las
portadas, difumina u oscurece el fondo, o añade una viñeta, con la intensidad que quieras.

Si falla el tráiler, Ambiente recupera la música disponible y vuelve a intentar reproducir el vídeo sin que tengas que cambiar de juego.

Si has elegido conservar el fondo de un tema, Ambiente te permite recuperarlo para Panel con
**Mostrar el mío igualmente**, sin perder tus imágenes ni la configuración.
Si Inicio tarda en cargar, Ambiente vuelve a intentar mostrar tu fondo fijado automáticamente.

Además es un reproductor para todo: tu música, radios de todo el mundo en un mapa, YouTube, Twitch
o canales de tele con listas M3U. Lo pones en cola, eliges repetir o aleatorio y te lo llevas a la
partida en un mini reproductor que manejas con el mando. Si Steam retira el mini reproductor,
el mando vuelve a Steam y la reproducción continúa. Y para no escribir enlaces con la
cruceta, escaneas un QR con el móvil y los mandas desde ahí.

Viene apagado, así que Steam se queda como siempre hasta que lo enciendes. En el
[vídeo](https://youtu.be/tSKquRbJgeg) lo ves en marcha.

## 📱 También en ARM

Panel no es solo para PC. Con Armada también funciona en consolas ARM, reconoce el modelo y el chip
y solo te enseña lo que ese hardware permite tocar. En el [vídeo](https://youtu.be/1BHufGK6nbo)
explico cómo montarlo paso a paso.

El dial de Potencia mueve la CPU y la GPU juntas o por separado: si un juego tira de gráfica, puedes
bajar la CPU y dejar la GPU arriba.

Y si tienes una AYN Thor, Panel puede usar la pantalla de abajo como panel táctil mientras juegas en
la de arriba.

## 🪟 También en Windows

Panel llega a Windows en early access, como widget de Xbox Game Bar y como app. Los temas ya
funcionan en el Big Picture de Steam igual que en Linux, sin CSS Loader: se instalan, se activan y
se ajustan desde el propio Panel. Los temas de teclado cambian el teclado en pantalla de Steam.
Windows conserva su propio teclado táctil. El resto de secciones enseña lo que lee tu equipo y se irá abriendo
poco a poco. En Temas eliges el aspecto del propio Panel: Cristal, Instrumento o Editorial. Si algo
no funciona como esperabas, desde Ajustes puedes mandarme un reporte.
El instalador incluye PawnIO para leer los sensores del procesador.

En **HUD**, activa la superposición y abre el editor para elegir una plantilla, cambiar el estilo
o crear tu propio diseño. Puedes ocultarla durante la partida con un atajo de teclado o mando.
Los FPS, el tiempo de fotograma y el 1 % bajo proceden de las presentaciones DXGI del juego.
Usa el modo ventana sin bordes para ver el HUD a pantalla completa.

En **Ajustes → Actualizaciones** puedes consultar las novedades e instalar la última versión sin
perder tus ajustes. La búsqueda diaria es opcional. Tú decides cuándo instalar.

Con Cromo en Big Picture, pulsa el botón Xbox una vez para abrir Game Bar o dos veces seguidas
para abrir el menú de Steam. Dentro de un juego, la doble pulsación abre el menú de pausa.

## 🕹️ Equipos

Lo pruebo todo en las máquinas que tengo en casa: **Steam Deck LCD y OLED, ROG Ally, ROG Ally X,
ROG Xbox Ally X, Legion Go, Legion Go S, Legion Go 2 y MSI Claw 8 AI+**, y en ARM, **AYN Thor,
AYN Odin 3, AYN Odin 2 Portal, Retroid Pocket 5, Retroid Pocket Nova y Anbernic RG Cube**.

Pero muchas más han recibido soporte: OneXFly Apex, GPD Win 5, GPD Win Max 3, GPD Win 4, GPD Win Mini, AOKZOE A1X, MSI Claw A8, MSI Claw 7 AI+, MSI Claw A1M, MSI Claw 8 EX AI+,
OneXPlayer X2 Mini Pro y unas cuantas más, incluso PC de sobremesa, la Steam Machine y la PS5 con Linux. Si tu
equipo no está en la lista, Panel mira qué se puede controlar en él y te enseña eso.

En Linux, Panel reconoce la **AYANEO FLIP 1S DS** y muestra las RPM del ventilador
si el kernel las publica mediante `ayaneo_ec`. En una instalación nueva, el control
de TDP empieza activado. Al actualizar se conserva la preferencia guardada en Ajustes.
Usa un solo gestor de TDP a la vez. Auto-TDP y el mantenimiento del TDP con batería
baja tienen ajustes independientes. El ajuste de batería baja cede mientras Auto-TDP está activo. Panel usa RyzenAdj sin modificar
y limita a 25 W los valores de STAPM, PPT rápido y PPT lento que aplica, tanto con
batería como con cargador. Guarda los límites exactos antes de tomar el control
y puede restaurarlos aunque superen los 25 W. Si cambia la fuente de alimentación
o no se puede confirmar, Panel no escribe los límites guardados hasta confirmar
de nuevo la fuente original. Esto restaura los valores guardados, no los de
fábrica. Los controles de CPU, GPU y ventilador quedan a cargo del sistema o de
las herramientas que ya uses.

## 📦 Instalación

Con [Decky Loader](https://decky.xyz/) instalado:

1. Descarga `Panel de Control.zip` de la [última versión](https://github.com/Hooandee/panel-de-control/releases/latest).
2. En Decky, entra en **Modo desarrollador → Instalar plugin desde ZIP** y elige el archivo.

Cuando haya una versión nueva, verás un aviso en el menú rápido. Si eliges **Más tarde**, el aviso
no volverá a aparecer hasta que salga otra versión. Puedes actualizar desde **Ajustes** cuando quieras.

## 💬 Errores e ideas

Si algo no va bien o echas algo en falta, lo más rápido es contármelo desde el propio Panel, en
**Ajustes → Enviar un reporte**. Puedes mandar un problema o una idea, y Panel adjunta solo la
información técnica de tu equipo que necesito para entenderlo, sin nada personal. También puedes
abrir un [issue](https://github.com/Hooandee/panel-de-control/issues) aquí en GitHub.
Al describirlo, puedes elegir el área afectada, incluida **UI / Interfaz**.

Si tienes un equipo que yo no tengo, tus reportes son lo que más me ayuda a pulirlo.

## 🔒 Privacidad

El aprendizaje para ajustar las sugerencias se guarda en tu equipo. Puedes desactivarlo o borrarlo desde Ajustes.

**Ajustes → Analíticas de uso** está activado por defecto. Panel de Control envía a PostHog (UE)
las funciones utilizadas, resultados, errores, modelo, sistema, versiones, temas y si hay un juego
abierto. Con un tema como Duo, también qué partes del tema abres y qué opciones suyas cambias, como mucho
una vez al día cada una. Un identificador por instalación permite seguir sesiones y relacionarlas con un reporte
que envíes. El reporte incluye una referencia a la última sesión enviada desde que abriste Panel,
si está disponible. No se envían nombres de juegos, texto de reportes ni grabaciones de pantalla a PostHog.
Al desactivar la opción se descartan los eventos pendientes y se detiene el envío.
Si falla el guardado, el envío sigue detenido durante esa sesión. Reintenta guardar antes de reiniciar.

En Decky, la analítica incluye la duración de las operaciones y, cuando se conocen, los valores anteriores,
solicitados y observados del TDP, núcleos activos, TDP automático, audio, CPU Boost y SMT.
Panel de Control agrupa las acciones en archivos JSONL locales. Envía cada lote a los 15 minutos
o antes si cambia el contexto, se alcanza el límite de 128 KB o se detecta un fallo urgente.
Los lotes pendientes sobreviven a reinicios. Se eliminan tras la confirmación del envío y
se descartan al procesar la cola si superan siete días o si hace falta espacio para respetar los 5 MB.

Si pones la escena del tiempo en la pantalla JSAUX PIXEL, Panel consulta en Open-Meteo el tiempo
de la ciudad que eliges mientras esa escena está puesta.
Si pulsas «Usar mi ubicación» al buscar ciudad, Panel pregunta a ipwho.is una ciudad aproximada
según tu IP, solo esa vez.

> [!WARNING]
> Panel funciona con permisos de root y cambia ajustes de potencia, temperatura y firmware. Está
> hecho para fallar de forma segura, pero lo usas bajo tu responsabilidad y sin garantía.

## ❤️ Agradecimientos

Panel de Control nació después de usar [SimpleDeckyTDP](https://github.com/aarron-lee/SimpleDeckyTDP)
de Aarron Lee. Fue lo que me animó a montar algo más grande, y desde entonces Panel ha seguido su
propio camino.

Gracias también a la comunidad de handhelds por todo lo que comparte, en especial a
[Handheld Daemon](https://github.com/hhd-dev/hhd), [PowerControl](https://github.com/mengmeet/PowerControl),
[Fantastic](https://git.ngram.ca/NG-SD-Plugins/Fantastic), [PowerTools](https://git.ngni.us/NG-SD-Plugins/PowerTools),
[RyzenAdj](https://github.com/FlyGoat/RyzenAdj), [decky-steamgriddb](https://github.com/SteamGridDB/decky-steamgriddb)
y a [Decky Loader](https://decky.xyz/), que es donde corre todo esto. Los detalles de licencias
están en [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

## Licencia

[GPL-3.0](LICENSE) © Hooandee. Si encuentras un fallo de seguridad, avísame en privado siguiendo la
[política de seguridad](SECURITY.md).
