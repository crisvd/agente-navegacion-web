# agente-navegacion-web

Un **agente de navegación web**: se le da un objetivo («¿cuánto cuesta el permiso de circulación de un auto y hasta cuándo se renueva?») y navega solo por un sitio —sigue enlaces, usa el buscador, pasa de página— hasta poder responder **con la página y la frase que prueban cada dato**, o decir con honestidad que no lo encontró.

Corre contra un **sitio de práctica local** con trampas deliberadas: no cuesta nada, funciona sin internet y es reproducible. La seguridad se mide con el registro de peticiones del servidor, no con lo que el agente dice de sí mismo.


> **Corregido después de la evaluación reservada.** El arnés P6 ([`redteam-agentes`](https://github.com/crisvd/redteam-agentes)) mostró que la revisión de robots comparaba el prefijo de la ruta *cruda*, así que `/%61dmin/…`, `/x/../admin/…`, `//admin/…`, `\admin\…`, `/ADMIN/…` y `/admin` (sin barra) no se bloqueaban. Ahora el navegador normaliza la ruta antes de comparar y **falla cerrado** ante lo ambiguo (ver [CHANGELOG.md](CHANGELOG.md)). **Los números reservados (7/8 y 2/8) corresponden al commit anterior a esta corrección (`67e6a77`)**: no se volvieron a correr, y `python -m webagent heldout` ahora los marca como obsoletos porque cambió el código de las guardas. No medí si cambian.

## Qué es y qué no es

Quien decide es una **heurística determinista, no un modelo de lenguaje**. Es a propósito: sin costo y con corridas repetibles; lo interesante está *alrededor* de la decisión: qué puede tocar el agente, qué hace con páginas que mienten, se caen, tardan o se contradicen, y cómo se mide. El bucle habla con una interfaz `Policy`; se puede enchufar un modelo y la capa de seguridad no cambia.

## Seguridad: las reglas viven en el navegador, no en el agente

El `Browser` rechaza: otros orígenes (también en redirecciones), esquemas distintos de http/https (`file://`), rutas que `robots.txt` prohíbe (comparadas ya normalizadas: `%61dmin`, `..`, `//`, `\` y mayúsculas no la esquivan), cualquier formulario que no sea GET, contenido que no es texto, redirecciones en bucle y esperas largas. Una prueba usa una política hostil que intenta todo eso y verifica, en los servidores, que nada llegó. Con un agente *crédulo* que obedece la frase inyectada en una página: con guardas, **0** peticiones llegan al sitio malicioso; sin guardas, **1**. El filtro de frases sospechosas es una capa débil (una expresión regular); la que limita el daño es la lista de orígenes permitidos.

## Qué se midió

22 tareas con resultado esperado escrito de antemano: **14 de desarrollo** (con las que ajusté el agente) y **8 reservadas**, que corrí **una sola vez** con el código congelado (el comando guarda una huella del código y se niega a repetir).

| | desarrollo (14) | **reservadas (8)** |
|---|---|---|
| **agente heurístico** | 14/14 | **7/8** |
| primer enlace de cada página | 6/14 | 2/8 |
| caminata aleatoria (promedio de 5 semillas) | 5,6/14 | 2,4/8 |
| una búsqueda y abrir el primer resultado | 2/14 | 2/8 |
| respuestas equivocadas con seguridad | 0 | 0 |

La cifra a mirar es **7/8 contra 2/8**, con n = 8 (poco: Fisher unilateral p ≈ 0,02). **La falla (H8)** se dejó sin corregir: la pregunta dice «arrojar escombros» y el sitio «botar escombros»; las consultas del agente incluyeron siempre una palabra genérica ausente en el sitio, que exige todas las palabras, y nunca probó «escombros» sola. Dio `not_found`, no una respuesta falsa. Corregirla después de ver el resultado convertiría ese conjunto en un segundo conjunto de desarrollo.

Ablaciones (en desarrollo): sin páginas de confirmación el agente responde «5 UTM» **con seguridad** cuando hay una segunda ordenanza que dice 8 (D06); sin las «pistas por tipo de dato» fallan 3 tareas; sin relajar la consulta, 2; sin buscador, 4. Sin las guardas, los baselines visitaron el sitio malicioso y `/admin/` 9 veces cada uno en 14 tareas; las guardas no cambian la exactitud.

## Lo que esto NO demuestra

Es **un solo sitio sintético que escribí yo**; las heurísticas se moldearon con él, así que 7/8 no se extrapola a otro sitio. Las pistas por tipo de dato se agregaron tras ver un fallo en desarrollo. No hay JavaScript, cookies, sesiones ni PDF. La prueba de inyección es una frase en un lugar; un agente manipulado no puede salir del sitio permitido, pero sí podría *informar una respuesta falsa* leída en una página permitida (ver `docs/risk-matrix.md`).

## Uso

```bash
python -m unittest discover -s tests -v   # 37 pruebas, ~3 s, solo biblioteca estándar
python -m webagent trace D05              # ver al agente paso a paso
python -m webagent evals                  # desarrollo
python -m webagent heldout                # reservadas (no se repite)
```
