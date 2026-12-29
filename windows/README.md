# Panel de Control para Xbox Game Bar

La versión de Windows es experimental. Ofrece un widget x64 para Xbox Game Bar,
un proceso auxiliar empaquetado y un servicio opcional. Incluye telemetría,
ajuste verificado del brillo y del volumen, y un primer control experimental de
potencia limitado a la ROG Xbox Ally X.

## Alcance inicial

- Identificación del modelo con el mismo catálogo que la versión de Linux
  (`shared/devices/catalog.json`), a partir de fabricante, modelo y placa.
- Interfaz en español, inglés, alemán, italiano y portugués de Brasil, según el
  idioma de Windows. Si no hay traducción, se muestra en inglés.
- Batería y estado de alimentación mediante la API de energía de Windows.
- Carga, temperatura, frecuencias y potencia según los sensores disponibles.
  El instalador incluye PawnIO para que el servicio pueda leer el procesador.
  La RAM en uso procede de Windows y la VRAM dedicada del adaptador que
  expone LibreHardwareMonitor. El presupuesto DXGI del proceso se conserva
  por separado para diagnóstico.
- El servicio obtiene el tiempo entre presentaciones DXGI del proceso de juego
  mediante ETW mientras el HUD está suscrito. No cuenta fotogramas mostrados
  por el monitor. Los sensores se actualizan por separado una vez por segundo.
- En HUD se puede activar la superposición, configurar un atajo y editar diseños.
  La ventana comparte las plantillas y el editor React de Linux. Se muestra sobre
  el juego de Steam en primer plano o en juegos a pantalla completa sin bordes
  reconocidos por Windows. Se oculta en pantalla completa exclusiva. No todos
  los motores presentan por DXGI. En equipos híbridos el HUD elige la GPU con
  mayor carga medida. El instalador prepara WebView2 si falta en el equipo.
  Los diseños se guardan en la carpeta de juegos guardados del usuario.
- Servicio opcional `PanelDeControlService`, que corre con permisos de sistema,
  da la temperatura de CPU al widget y es el único proceso autorizado para
  tocar los registros de potencia ASUS. Si no está en marcha, el widget lo dice
  y sigue funcionando con lo demás.
- Tarjeta de diagnóstico que enseña qué vías de hardware encuentra el servicio
  en cada equipo (WMI del fabricante, ATKACPI, driver de sensores) y si hay
  software del fabricante en marcha que también controle potencia o
  ventiladores. Solo mira; no escribe nada.
- Lectura y ajuste del volumen principal del dispositivo de audio predeterminado
  mediante Windows Core Audio.
- Lectura y ajuste del silencio principal del mismo dispositivo mediante la
  capacidad estándar de Windows Core Audio.
- Lectura y ajuste del brillo real del panel integrado mediante
  `WmiMonitorBrightness`, `WmiMonitorConnectionParams` y
  `WmiMonitorBrightnessMethods.WmiSetBrightness` en `root\wmi`.
- Estados explícitos para dato disponible, no disponible, permiso requerido y
  fallo de lectura o control.
- Canal de control independiente, limitado al paquete y al usuario actual, para
  que una lectura lenta de hardware no bloquee el volumen.
- Canal de brillo independiente con timeout acotado, para que WMI no bloquee
  telemetría ni audio.
- Tarjeta de potencia con arco, pasos de 1 W y presets del catálogo para el
  perfil exacto `rog_xbox_ally_x`. La escritura está desactivada al iniciar y
  requiere activar un opt-in experimental en cada ejecución del servicio.

Cada operación abre el endpoint de reproducción predeterminado actual
(`eRender`/`eConsole`). El volumen y el silencio principal se leen con Core
Audio y el silencio se cambia con `GetMute`/`SetMute`. Después de una escritura,
el companion vuelve a leer el valor en esa misma sesión: el volumen solo se da
por aplicado dentro de una tolerancia de 0,01 y el silencio solo cuando el valor
observado coincide exactamente con el solicitado. Si el readback falla o no
coincide, el widget conserva el estado observado cuando existe y muestra el
cambio como no verificable, nunca como aplicado.

No hay reintento después de una escritura, incluida una cuyo resultado sea
incierto. Tampoco se persiste ni reaplica la intención de volumen o silencio,
ni se controla el audio o el silencio por aplicación. El control corresponde al
endpoint principal de Windows; una aplicación en modo exclusivo puede impedir
la verificación y se informa como tal.

El widget y el companion nunca acceden al hardware de potencia: solo solicitan
operaciones al servicio. En cada escritura, el servicio relee si el equipo está
con batería o cargador, limita la consigna al catálogo (25 W en batería y 35 W
con cargador) y envía el mismo valor a PL1/SPL, SPPT y FPPT. Si detecta alguno
de los servicios de Armoury Crate vigilados por el inventario R4, rechaza la
operación antes de tocar el firmware. Un rechazo de `DEVS` detiene los raíles
restantes y se muestra como rechazado; un fallo de transporte o una lectura
discordante se muestra como no verificable.

El candidato de readback usa `DSTS` sobre A3, A0 y C1. Solo se muestra
`Aplicado` cuando las tres lecturas devuelven exactamente la consigna; este
mecanismo sigue marcado como no validado hasta probarlo físicamente en una
RC73XA. No hay PawnIO ni RyzenSMU en esta ruta.

El opt-in no se persiste, y no hay reaplicación automática ni rollback. Al
desactivarlo se detienen las escrituras y el widget explica que, para devolver
el control al fabricante, se puede reiniciar o volver a abrir Armoury Crate;
esa recuperación también permanece sin verificar físicamente. No se escriben
ventiladores, reloj de GPU, batería ni otros controles de firmware. Un campo sin
lectura verificable aparece como `Sin datos`; nunca se sustituye por un valor
inventado.

El brillo se habilita por capacidad, sin usar fabricante ni DMI. El companion
exige exactamente una instancia activa cuyo `InstanceName` coincida entre la
conexión, la lectura y el método WMI. La conexión debe estar documentada por
Windows como LVDS, DisplayPort/UDI embebido o interna, y debe publicar niveles,
readback y `WmiSetBrightness`. La intención se ajusta al nivel anunciado más
cercano, se escribe una vez y se relee la misma instancia. Solo se informa como
aplicada cuando el valor observado queda a un punto porcentual o menos del nivel
solicitado.

Un timeout o una respuesta perdida después de empezar la escritura se considera
indeterminado y no provoca otro envío. El siguiente refresco solo lee el estado;
nunca persiste ni reaplica una intención anterior. Mostrar el widget, iniciar el
companion, reanudar Windows o cambiar la configuración de pantallas tampoco
escribe brillo.

Esta vertical controla únicamente el panel interno que Windows expone mediante
esas clases. No implementa DDC/CI, monitores externos, HDR ni selección entre
varias pantallas. Si falta una capacidad, hay más de una candidata o Windows
deniega acceso, el slider queda deshabilitado con un estado explícito sin afectar
al resto del widget.

LibreHardwareMonitor solo se inicializa cuando el equipo es un modelo reconocido
del catálogo. En cualquier otro, el companion conserva únicamente la lectura
estándar de batería/AC y marca el resto como dispositivo no reconocido.
Reconocer un modelo no significa que esté probado en Windows.
El volumen, el silencio y el brillo no dependen de esa identificación: se
habilitan por capacidades estándar de Windows. El audio requiere un endpoint
predeterminado y el brillo la coincidencia verificable del panel integrado
descrita arriba.

## Temas de Steam

Los temas de Panel de Control también funcionan en Windows, sin CSS Loader ni
Decky. El companion hace ese trabajo: descarga el tema del catálogo oficial,
comprueba su tamaño y su SHA-256, lo instala y lo aplica en Steam en modo Big
Picture (inicio, acceso rápido, menú y notificaciones). Las animaciones y
efectos propios de cada tema, como el menú orbital o los planetas que siguen la
curva en Eclipse, usan el mismo código que en Linux.

Para que funcione, Steam tiene que arrancar con la depuración remota activada
(el fichero `.cef-enable-remote-debugging` en la carpeta de Steam). Desde la
sección Temas del widget se activa con un botón que también reinicia Steam; solo
hace falta una vez. Ese puerto solo escucha en el propio equipo, igual que en
SteamOS con Decky.

Los nombres de clase de Steam cambian entre versiones. Para que un tema no se
rompa al actualizar Steam, cada clase se traduce a la que usa de verdad el Steam
instalado, con la misma tabla pública que usa CSS Loader.

El widget solo da un tema por aplicado cuando Steam lo confirma en todas sus
pantallas y, si el tema trae animaciones, cuando también están en marcha. Los
temas se vuelven a aplicar solos si Steam recarga una pantalla o se reinicia, y
el companion arranca al iniciar sesión para que el tema esté desde el principio.

## Compilar

Requisitos:

- Windows 11 x64.
- Visual Studio 2022 con **Universal Windows Platform development** y el SDK de
  Windows 11 22621.
- .NET SDK 8.
- Xbox Game Bar instalada y actualizada.

Desde una terminal de desarrollador:

```powershell
dotnet restore windows\src\PanelDeControl.Hardware\PanelDeControl.Hardware.csproj --locked-mode
msbuild windows\src\PanelDeControl.GameBar\PanelDeControl.GameBar.csproj /restore /target:Build /property:RestoreLockedMode=true /property:Configuration=Release /property:Platform=x64 /property:AppxPackageSigningEnabled=false /property:GenerateAppxPackageOnBuild=true /property:AppxBundle=Never
```

El paquete generado no está firmado. Para una instalación reproducible fuera de
Visual Studio hace falta firmarlo con un certificado cuya identidad coincida con
el `Publisher` del manifiesto.

## Probar en un equipo

Hace falta hacerlo una vez en cada equipo:

1. Activar el **Modo de desarrollador** en Configuración > Sistema > Para
   programadores.
2. Instalar y arrancar **OpenSSH Server** (Configuración > Sistema >
   Características opcionales) y dejar entrar con tu clave SSH.

Después, desde el ordenador de desarrollo, un solo comando instala la última
compilación correcta de la CI de la rama actual:

```bash
scripts/deploy-windows-device.sh usuario@equipo
```

`--dry-run` enseña cada paso sin tocar nada y `--run-id` elige otra compilación.
Con `--with-service` también instala el servicio `PanelDeControlService` en
`Program Files`, con arranque automático (hace falta entrar por SSH con una
cuenta de administrador), y
`--remove-service` lo quita.
El paquete de la CI no está firmado, así que se registra desde su contenido
descomprimido, como hace Visual Studio. Registrar de nuevo borra la
instalación anterior del widget.

## Analítica opcional

Las versiones oficiales incluyen el token público de proyecto y activan por defecto
**Ajustes → Analíticas de uso**. Desactivarlo cancela el envío, descarta la cola y
guarda la elección en `%LOCALAPPDATA%\PanelDeControl\analytics-disabled`.
En desarrollo se requiere `PDC_POSTHOG_PROJECT_TOKEN`. Usa `PDC_ANALYTICS_TEST=1`
para separar las pruebas de producción. `PDC_ANALYTICS_OPT_IN=0` fuerza el apagado.

Reutiliza las respuestas de Temas para registrar el resultado de operaciones,
los temas oficiales instalados y habilitados y la sección visible al abrir o
recuperar el primer plano de Game Bar. No cuenta cada cambio de pestaña.
Solo admite los identificadores de `shared/contracts/analytics/v1.json`.
Los envíos se agrupan en memoria y pueden perderse al cerrar, sin conexión o con la cola llena.
El identificador aleatorio se guarda en `%LOCALAPPDATA%\PanelDeControl\analytics-id`.
El perfil de PostHog muestra el modelo del catálogo cuando está disponible, un código corto,
la referencia de soporte, el entorno, la versión y los temas oficiales instalados y activos.
Los reportes incluyen `environment.support_ref` cuando su hash ya está disponible.

## Validación física pendiente

Esta validación no bloquea el desarrollo automatizado, pero sí cualquier
declaración de compatibilidad física. En una ROG Xbox Ally X RC73XA:

1. Instalar el paquete y abrir Xbox Game Bar con `Win+G`.
2. Abrir **Panel de Control** desde el menú de widgets.
3. Confirmar que el widget puede enfocarse y manejarse con el mando.
4. Comparar fabricante y producto con `Win32_ComputerSystem`.
5. Registrar qué lecturas aparecen, su proveedor y sus rangos durante batería,
   corriente, reposo y reanudación.
6. Ajustar el volumen y activar/desactivar el silencio principal con teclado y
   mando; comparar ambos estados con el mezclador de Windows.
7. Cambiar el dispositivo de audio predeterminado y confirmar que la siguiente
   lectura usa el endpoint nuevo sin reaplicar valores anteriores.
8. Comprobar con una aplicación en modo exclusivo que un readback bloqueado o
   discordante no produce un falso estado de éxito.
9. Ocultar y volver a mostrar el widget durante una operación de silencio y
   confirmar que no reaplica la intención anterior; confirmar además que al
   cerrar el widget el proceso auxiliar termina tras su periodo de inactividad.
10. Comparar el porcentaje de brillo mostrado con el slider de Windows, cambiarlo
    con teclado y mando y confirmar que el valor visible procede del readback.
11. Desconectar o deshabilitar el panel integrado, denegar WMI cuando sea posible
    y confirmar los estados no disponible, permiso denegado y fallo sin escrituras
    repetidas.
12. Ocultar/mostrar el widget, suspender/reanudar y conectar una pantalla externa;
    confirmar que esos eventos no cambian ni reaplican el brillo.
13. Confirmar que un sensor ausente aparece como `Sin datos` y que un valor real
    de cero se conserva.
14. En batería, activar el opt-in y solicitar por debajo, dentro y por encima del
    rango; confirmar que PL1/SPL, SPPT y FPPT reciben el mismo valor y nunca más
    de 25 W.
15. Repetir con cargador y confirmar un techo de 35 W, incluida una transición
    batería/cargador inmediatamente antes de escribir.
16. Confirmar con `DSTS` que A3, A0 y C1 coinciden antes de mostrar `Aplicado`;
    forzar ausencia o discordancia de una lectura y comprobar `No verificable`.
17. Forzar un rechazo de `DEVS` y comprobar `Rechazado`, sin presentarlo como
    falta de verificación.
18. Abrir Armoury Crate y confirmar que el widget explica el conflicto y que no
    se produce ninguna escritura; cerrarlo y comprobar que el control puede
    volver a habilitarse manualmente.
19. Desactivar el opt-in, ocultar/mostrar el widget y reiniciar el companion y el
    servicio; confirmar que no se escribe ni reaplica nada. Verificar por
    separado si reiniciar o reabrir Armoury Crate devuelve el control al
    fabricante.

Hasta completar esta prueba, las lecturas de CPU y GPU son candidatas
experimentales y el control de volumen/silencio no tiene compatibilidad física
confirmada. El control de brillo tampoco tiene compatibilidad física confirmada
y su alcance permanece limitado al panel integrado. El control de potencia, su
readback DSTS y la recuperación del control del fabricante tampoco tienen
compatibilidad física confirmada.
