# Hoja de ruta de Oniel

Las tareas pendientes, ordenadas, y los principios con los que se construyen. Última revisión: 26 de noviembre de 2026, contrastada con `main`, las incidencias y las PR.

La red se amplía línea a línea para que el atlas sea cada vez más completo y preciso. Una incorporación debe ayudar al lector a entender qué conecta y distinguir lo comprobado de lo que queda por documentar. Las prioridades siguen el [propósito del atlas](diseno.md#propósito-del-atlas). Cada tarea deja un mecanismo que la siguiente puede reutilizar.

## Cómo se usa

- El usuario aprueba las tareas y su orden en la [cola de GitHub #344](https://github.com/ebotiab/Oniel/issues/344). Cada incidencia explica por qué se hace, los datos necesarios, qué cambia, cuándo está hecha y de qué depende. Esta hoja recoge las propuestas y los principios de arquitectura. Las entregas se registran en `docs/historial.md`.
- El gestor toma la primera tarea marcada `lista` con las dependencias resueltas. Comprueba las sesiones, ramas y PR existentes antes de reservarla. Registra el identificador de la sesión independiente en la incidencia y la marca `en curso`. Si surge un bloqueo, deja la causa y la etiqueta `bloqueada` para poder reanudarla.
- Las tareas que regeneran `frontend/public/data/` comparten la instantánea, los recuentos y la documentación. Solo una ocupa el turno de datos, hasta que el cambio esté fusionado y verificado en producción según `AGENTS.md`. Puede avanzar a la vez una tarea independiente de visor, código del backend o documentación.
- La PR que termina una tarea cierra su incidencia (`Closes #N` en la descripción, en inglés: GitHub no reconoce «Cierra #N»), retira su línea de la lista de abajo y añade una entrada de dos o tres frases al final de `docs/historial.md`; lo aprendido va a `docs/datos.md`, `docs/simulacion.md`, `docs/diseno.md` o `docs/despliegue.md`.
- Si al hacer una tarea aparece otra, no se hace de paso: se abre una incidencia nueva con el mismo formato (Por qué / Qué datos usa / Qué toca / Hecha cuando / Depende de), con sus etiquetas (`arquitectura`, `datos`, `visor`, `analisis`, `infraestructura`), y se añade a la lista en el sitio que le corresponda. La antigua lista de pendientes menores (#31) está cerrada, con todos sus puntos terminados.
- Las decisiones de diseño siguen `docs/diseno.md`. Si una tarea necesita una representación nueva (un trazo, un color, un panel), se propone al usuario y, decidida, se anota allí antes de implementarla.
- Toda fuente nueva se registra en `backend/data/curated/sources.json` y su fichero crudo va a `backend/data/raw/` con la fecha en el nombre. Sin fuente, el dato no entra.
- Todo lo que roce los accidentes de Adamuz (18 de enero de 2026) y Urda (28 de octubre de 2026) va en tono sobrio y neutro: hechos, fechas y fuente.

## Hecho hasta ahora

El registro de lo ya fusionado, PR a PR, está en [historial.md](historial.md). No hace falta leerlo para empezar una tarea: se busca en él cuando se necesita saber cuándo y por qué entró algo.

**Fusionado** significa que el cambio está en `main`; **verificado** añade la comprobación exigida por su alcance, incluida producción cuando corresponde. **En ejecución** identifica trabajo iniciado que aún no ha completado la entrega; **pendiente** conserva su lugar y sus dependencias, aunque esté bloqueado por una fuente externa.

Al revisar esta hoja, #265 está fusionada en la [PR #300](https://github.com/ebotiab/Oniel/pull/300), que recoge su verificación de las fichas y los datos en producción el 26 de noviembre. La integración visor–API del CI está fusionada en la [PR #303](https://github.com/ebotiab/Oniel/pull/303). El verificador estricto de despliegues está fusionado en la [PR #302](https://github.com/ebotiab/Oniel/pull/302), pero su comprobación del commit de fusión en producción sigue pendiente de evidencia concluyente: la fusión no acredita ese resultado. Los horarios de SNCF están fusionados en la [PR #304](https://github.com/ebotiab/Oniel/pull/304) y #230 está cerrada; su verificación en producción está completada, confirmada por el usuario al iniciar #220.

## Principios de arquitectura

Oniel tiene que entenderse sin saber de ferrocarril y crecer durante años. Estos principios evitan que cada dato o capa nueva traiga su propio caso particular; la incidencia que materializa cada uno va entre paréntesis.

1. **Se entiende sin saber de ferrocarril.** Cada ficha dice primero lo esencial en lenguaje llano y guarda plegado el detalle (puntos kilométricos exactos, códigos, fuente y fecha), para que no estorbe. A quien trabaja en el sector puede serle útil, pero nada se diseña para él ni se añade complejidad por él (#15).
2. **Todo dato con fuente y fecha, como estructura.** Un dato no es un texto con una nota al pie sino un valor con `source_id`, `checked_on` y, cuando la tiene, su vigencia. Así el visor puede citar la fuente junto a cada cifra y una revisión programada puede saber qué dato envejece.
3. **Anotaciones de red: un modelo común.** Todo lo que pasa sobre la red entre dos fechas según una fuente (interrupciones, obras, proyectos, cambios de servicio) comparte un modelo con tipo, alcance, estado, fechas y fuentes. Un tipo nuevo es una entrada en un registro, no una tabla, un endpoint y una capa nuevos. Hecho en #17: `AnnotationSpec`, `anotaciones.json`, tabla `annotations` y `GET /api/annotations` (`docs/datos.md`, «Anotaciones de red»).
4. **Atributos de tramo por secciones.** Lo que cambia a lo largo de una línea (vías, electrificación, señalización, velocidad, ancho) se declara de nodo a nodo con un único mecanismo que lo reparte a los tramos, valida su cobertura y lo muestra. Hecho en #19: `attribute_sections` en la especificación de cada línea, tabla `segment_attributes`, `attributes` en cada tramo de la API y de la instantánea, y la lista `SEGMENT_ATTRIBUTES` del visor (`docs/datos.md`, «Atributos de tramo»). La señalización (#20) entró así: secciones, tres reglas y tres entradas de la lista.
5. **Grafo y escenarios.** Un grafo único de todas las líneas cargadas y un escenario serializable (una lista de modificaciones: cerrar tramos, añadir un enlace, cambiar una velocidad). De ahí salen la simulación de cierre, el comparador de recorridos y los «¿y si?» que vengan, con un solo cálculo (#23).
6. **Conjuntos de datos fechados.** Cada horario importado es un conjunto con fuente, fecha de descarga y validez; refrescar añade, no sustituye. Así se puede decir cómo ha cambiado el servicio en una estación o un tramo. Hecho en #21: tabla `datasets`, lista `feeds` de `sources.json` y conjunto activo por fuente y día (`docs/datos.md`, «Conjuntos de datos»). Desde #27 las fichas comparan los conjuntos de una misma fuente («Evolución del servicio»). Desde #29 el de Renfe lo añade cada semana un flujo que abre una PR.
7. **Registro de capas en el visor.** Cada capa declara sus datos, su estilo, su entrada de leyenda, su ficha y, si tiene ficha propia, su ruta. Añadir una capa no toca las demás. Empezado en #17 con las anotaciones: `frontend/src/app/annotationLayers.ts` tiene una entrada por tipo, y el mapa, el esquema, la leyenda, la ficha y las listas leen de ella. Desde #18 los proyectos tienen ficha en `/proyecto/<id>`; las interrupciones se muestran en las fichas de la red y en cobertura, sin ruta propia (`ruta: null`). `frontend/src/app/state.ts` construye e interpreta las rutas declaradas por cada capa.
8. **Toda vista tiene ruta en la URL.** Una línea, un nodo, un tramo, un proyecto, un escenario, una comparación o un término del glosario se pueden compartir con un enlace exacto (#15). Desde #107 la ruta es una dirección limpia, sin almohadilla, que una sola función construye y otra interpreta (`docs/diseno.md`, «Rutas»).
9. **La red se carga por partes.** El visor arranca con un índice ligero de toda la red (líneas, nodos sin textos, geometría simplificada) y pide el detalle de cada línea cuando se abre o cuando el mapa se acerca a ella; añadir una línea apenas cambia lo que pesa el arranque. El grafo entero va en el índice, así que buscar, enlazar y calcular recorridos no dependen de qué líneas se hayan cargado. Hecho en #43: `index.json` y `lines/<id>.json` (que sustituyen a `network.json` y `segment-counts.json`, ya retirados), `GET /api/lines` y `GET /api/lines/{id}`, con las medidas en `docs/datos.md`, «Instantánea estática».

## Orden

Se conserva la prioridad de pulir lo cargado antes de añadir líneas: las ocho incidencias de aquella revisión ya están cerradas. «Ampliar la red» mantiene el orden de sus etapas y las tareas de datos siguen entrando de una en una. El refresco de Ouigo (#282), descrito abajo, está pendiente de un fichero oficial de relevo. Quedan dos tareas de infraestructura.

- **Sustituir mypy y pyright por ty** ([#243](https://github.com/ebotiab/Oniel/issues/243), `infraestructura`). El editor ya usa ty estable y el CI comprueba sus diagnósticos. La sustitución sigue pendiente por la cobertura de las anotaciones, los retornos de `Any` y las filas opcionales de asyncpg. La [guía del backend](../backend/README.md#python-en-vs-code) recoge la comprobación con la versión 1.3.0.
- **Formatear el visor con oxfmt** ([#247](https://github.com/ebotiab/Oniel/issues/247), `infraestructura`). No se empieza hasta que oxfmt, el formateador de la familia de oxlint, publique su versión estable. Se evaluó el 18 de noviembre de 2026 con la 0.79.0, en beta. El código ya es uniforme, así que la ganancia hoy es pequeña, y adoptarlo pide un reformateo único de entre 49 y 93 ficheros según el ancho de línea, que decide el usuario. Se hace sin ninguna PR del visor abierta. Las medidas están en la incidencia.

Las que vengan se añaden aquí como incidencias nuevas, con el formato de «Cómo se usa».

## Pulir lo cargado

La revisión del 22 de noviembre de 2026, sobre `main` (`0f4c9d7`) y producción, dio lugar a #260–#267. Las ocho están cerradas y sus cambios fusionados; #265 fue la última, en la PR #300. Sus resultados y límites están en [historial.md](historial.md) y [revision-datos-265.md](revision-datos-265.md). No queda ninguna tarea abierta de aquella revisión.

Los [refuerzos de Madrid a Ciudad Real](https://github.com/ebotiab/Oniel/issues/370) de los días 15 y 16 de diciembre siguen la línea convencional por Alcázar de San Juan y Manzanares. La comprobación de la reapertura de la alta velocidad queda en [#348](https://github.com/ebotiab/Oniel/issues/348).

Las [inversiones de marcha](https://github.com/ebotiab/Oniel/issues/386) tienen horas y sentido propios en la ficha del tramo y en la simulación. El recuento incluye una sola vez cada tren.

En [València](https://github.com/ebotiab/Oniel/issues/435) las dos terminales tienen accesos distintos. La 044 enlaza la alta velocidad con la costa por la bifurcación Jesús. Los AVE de Madrid a Castelló invierten la marcha en Joaquín Sorolla y el regional de la Estació del Nord no entra en ella.

**Mantenimiento pendiente de los horarios.** [#282](https://github.com/ebotiab/Oniel/issues/282): el fichero de Ouigo cargado termina el 12 de diciembre de 2026. El 16 de diciembre, la consulta del PAN volvió a dar 403. [Los horarios comerciales de Ouigo](https://www.ouigo.com/es) no incluyen el permiso de reutilización que necesitamos. Se mantiene la búsqueda de un fichero autorizado con servicio posterior al día 12. Mientras tanto, [#358](https://github.com/ebotiab/Oniel/issues/358) permite indicar la cobertura parcial, que ya se aplica al renovar Renfe en [#342](https://github.com/ebotiab/Oniel/issues/342). Desde [#363](https://github.com/ebotiab/Oniel/issues/363) se revisa el calendario efectivo en cada edición de Renfe y se señalan los días con muy pocos trenes o sin datos. El [extracto de SNCF](horarios-sncf.md#renovación-del-16-de-diciembre-de-2026) de [#359](https://github.com/ebotiab/Oniel/issues/359) llega hasta el 31 de mayo de 2027. Se sigue por separado el acceso de los TER a Portbou en [#368](https://github.com/ebotiab/Oniel/issues/368). Véanse «Cobertura parcial de horarios» y «Refresco de los horarios» en `docs/datos.md`.

La línea Ávila – Salamanca por Peñaranda ([#316](https://github.com/ebotiab/Oniel/issues/316)) completa el recorrido desde Príncipe Pío. También se puede llegar a Salamanca desde las dos estaciones de Medina del Campo. El enlace de Grisén a Cabañas de Ebro se recorre desde el 23 de diciembre de 2026. Queda por precisar con Adif en qué aguja de Grisén se separan las vías ([#310](https://github.com/ebotiab/Oniel/issues/310)). El enlace de El Chaparral a Arroyo de la Herrera ya se puede recorrer en los dos sentidos. El [enlace de Perales del Río](https://oniel.vercel.app/linea/enlace-perales-del-rio) une Vallecas y Los Gavilanes para los AVE de Barcelona a Andalucía que pasan al sur de Madrid ([#329](https://github.com/ebotiab/Oniel/issues/329)).

## Ampliar la red

La red crece poco a poco, una línea por PR, con «Añadir otra línea» de `docs/datos.md`, y por etapas. Las incidencias abiertas, en este orden:

**Granada y Jaén.** Para que el comparador de recorridos enseñe los dos caminos de Madrid a Granada. Hecha: la línea convencional Linares-Baeza – Moreda – Granada (#101), el ramal Espelúy – Jaén (#102) y la alta velocidad de Córdoba a Granada por Antequera (#103), que entró como dos líneas. La línea de alta velocidad Córdoba – Málaga llega ya hasta Málaga-María Zambrano (#118).

**Levante.** Para ver por qué los trenes de Madrid a Valencia y Alicante dejaron el camino de Alcázar y Albacete. Hecha: la línea convencional Alcázar de San Juan – Albacete (#114), la de alta velocidad Madrid – Cuenca – Valencia (#115) y la de alta velocidad Albacete – Alicante (#116). El comparador enseña los dos caminos de Madrid a Albacete: 277,6 km y 1 h 46 min por Alcázar, 313,6 km y 1 h 5 min por Cuenca. La línea de Valencia empieza ya en Madrid-Chamartín (#168), de donde salen casi todos sus trenes.

**Murcia.** Hecha: la línea de alta velocidad Monforte del Cid – Murcia (#170), que cierra el corredor de Levante y, con él, los corredores de alta velocidad más usados desde Madrid. El comparador enseña Madrid – Murcia: 529,5 km y 2 h 3 min desde Madrid-Chamartín. El enlace de Monforte del Cid, por el que llegan a ella los trenes de Alicante, se cargó después como una línea corta que cuelga de ella: de Alicante a Murcia el comparador da 88,4 km.

**Norte y noroeste.** Hechas: la línea de alta velocidad Madrid – Segovia – Valladolid (#171), la puerta de todo el norte, la de Valladolid a León por Palencia (#172), la de Olmedo a Ourense por Zamora (#174), el camino a Galicia, la de Venta de Baños a Burgos (#173) la de León a Oviedo y Gijón por la variante de Pajares (#176) la convencional de Burgos a Vitoria por Miranda de Ebro (#177), la convencional de Miranda de Ebro a Bilbao por Orduña (#219), la continuación de Vitoria por Altsasu y San Sebastián hasta Irún (#220) y las dos de Galicia, la alta velocidad de Ourense a Santiago y la de A Coruña a Vigo por Santiago, el Eje Atlántico (#175). El comparador enseña Madrid – León: 344,6 km desde Madrid-Chamartín; Madrid – Ourense, 461,4 km; Madrid – Zamora, 231,5 km; Madrid – Burgos, 303,2 km; Madrid – Oviedo, 445,5 km, Madrid – Gijón, 477,1 km; Madrid – Vitoria, 420,5 km; Madrid – San Sebastián, 549,0 km; Madrid – Irún, 565,9 km; Madrid – Bilbao, 491,1 km; Madrid – A Coruña, 610,6 km, y Madrid – Vigo, 639,8 km por Conxo y 643,0 km por Santiago. El orden de las demás lo marcan las dependencias: cada línea cuelga de un nodo que carga la anterior. De Vitoria a Irún está cargada la línea convencional; la continuación a Hendaya sigue a trazos. En Galicia quedan a trazos, sin incidencia abierta, las líneas convencionales de Ourense a Vigo y a Monforte de Lemos y Lugo, la de A Coruña a Ferrol y a Lugo, la línea antigua de Ourense a Santiago por Lalín, las vías antiguas de Padrón y de Redondela a Vigo-Guixar, con la salida hacia Portugal. El enlace de Conxo (#322) ya conecta la línea de Ourense con el Eje Atlántico. Logroño y Pamplona están cargadas desde Zaragoza (#213); la línea de Logroño a Miranda de Ebro por Haro (#335) completa la continuidad con Bilbao. La convencional Pamplona–Altsasu y su enlace hacia Vitoria (#343) completan el corredor de Navarra hacia el País Vasco. Los regionales de León y Valladolid a Gijón ya siguen la rampa de Pajares por Busdongo (#587). La variante cuenta una sola vez cada tren que ofrece plazas de Media Distancia e indica los dos números en los tramos compartidos (#594). En El Padrún se distinguen la vía directa y la de Olloniego. El 18 de diciembre se ha comprobado el paso del 04060 y del 04170 por la segunda (#592). Entre Pola de Lena y Ujo se distinguen la vía del túnel de Villallana y la que sigue el río. Nueve pasos por el río tienen posiciones de Renfe de los días 17 y 18 de diciembre (#598). Queda a trazos el ramal de Villabona de Asturias a Avilés. El ramal de Soto de Cerrato, por el que los trenes de Palencia llegan a la línea de Burgos, ya está cargado como enlace (`enlace-soto-de-cerrato`, `link_of: lav-venta-de-banos-burgos`) desde la [PR #279](https://github.com/ebotiab/Oniel/pull/279), con datos e instantánea en `main`. Las zonas de la lista ya están en el registro: Valladolid – León y Venta de Baños – Burgos van en «Castilla y León»; Olmedo – Ourense y las dos de Santiago, en «Galicia»; León – Gijón, Burgos – Vitoria y Vitoria – Irún, en «Asturias, Cantabria y País Vasco». El encuadre del mapa ya es la península entera (`docs/diseno.md`, «Encuadre»).


**Extremadura.** Para ver qué parte del camino de Madrid a Badajoz es nueva y cuál no. Hecha (#179): la línea convencional Madrid – Talavera de la Reina – Plasencia, la de alta velocidad Plasencia – Cáceres – Badajoz, la convencional Aljucén – Mérida y la línea antigua Monfragüe – Cañaveral – Cáceres. Al oeste de Mérida las vías de La Isla a San Nicolás y los tres enlaces de la 520 con la 026 separan los trenes que pasan por Montijo o por Guadiana (#540). Se sigue investigando el itinerario del 17031 (#607). Desde Badajoz, el Regional Raiano de CP sigue hasta la frontera de Elvas por la línea 508 (#362). Quedan a trazos las líneas de Cáceres a Valencia de Alcántara, de Mérida a Sevilla por Zafra y de Mérida a Ciudad Real.

**Completar la alta velocidad.** Lo que le falta a la red de alta velocidad en servicio, después del norte. Hecha: la línea de alta velocidad Barcelona – Girona – Figueres (#204), que continúa la de Madrid hasta el límite con la sección internacional de Perpiñán y entra como línea aparte, porque Ouigo e Iryo acaban en Barcelona. Se ha comprobado el paso por La Sagrera y corregido el trazado de un túnel entre Girona y Figueres (#379). La sección internacional se recorre hasta la frontera dentro del túnel del Pertús (#360), con los AVE a Lyon y Marsella y los TGV de SNCF entre París y Barcelona (#230 y #359). También están hechos los ramales de La Sagra a Toledo y de Zaragoza a Huesca (#205). El comparador enseña Madrid – Toledo, 74,9 km desde Madrid-Puerta de Atocha, y Madrid – Huesca, 390,7 km. Quedan a trazos, sin incidencia abierta, la línea convencional de Tardienta a Monzón y Lleida y la de Huesca a Jaca y Canfranc.

**Media distancia.** Las líneas convencionales con más viajeros fuera de Cercanías y las capitales que aún no están en el mapa. Ninguna carga servicios de Cercanías. Hechas, cada una con lo que deja a trazos:

- La línea Sevilla – Cádiz (#206), que sigue desde Sevilla-Santa Justa; el comparador enseña Madrid – Cádiz, 622,7 km. Queda a trazos, sin incidencia abierta, la línea de Utrera a Marchena, Osuna y Bobadilla, por la que van los trenes de Sevilla a Málaga.
- La línea convencional Barcelona – Girona – Portbou (#210), por Granollers, que comparte con la alta velocidad Barcelona-Sants y Girona: el comparador enseña los dos caminos de Barcelona a Girona y a Figueres. Quedan a trazos, sin incidencia abierta, la línea del Maresme, de Maçanet-Massanes a Barcelona por la costa, y la continuación de Portbou a Cerbère.
- La línea Tarragona – Vilanova i la Geltrú – Barcelona (#209), que sale de la de València en La Feredat y llega a Barcelona-Sants por la costa; el comparador enseña València – Barcelona por ella, 345,9 km. El ramal de Salou-Port Aventura llega a Tarragona y el de Tortosa se une al tronco en L'Aldea (#385). Quedan a trazos las líneas de Reus a Móra la Nova, Caspe y Zaragoza, de Valls y La Plana-Picamoixons a Lleida y de Sant Vicenç de Calders a Barcelona por Vilafranca del Penedès (#365).
- La línea València – Xàtiva – Alicante (#208), que une València-Estació del Nord y Alicante-Terminal por el nudo de La Encina; el comparador enseña València – Alicante, 183,1 km. La prolongación por Almansa y el enlace La Encina–Caudete permiten comparar el camino convencional desde Madrid con la alta velocidad (#269). Quedan a trazos, sin incidencia abierta, la de Xàtiva a Alcoi y la convencional de Alicante a Murcia. La alta velocidad de València a La Encina por Xàtiva está en obras y figura como proyecto: cuando entre en servicio será una línea nueva.
- La línea convencional Madrid – Ávila – Medina del Campo – Valladolid (#211), el camino del norte anterior a la alta velocidad: sale de Madrid-Chamartín y el comparador enseña los dos caminos de Madrid a Valladolid, 178,6 km por Segovia y 250,1 km por Ávila. El enlace de Madrid-Príncipe Pío a Pinar de las Rozas por Pozuelo ya está cargado con sus regionales (#308). Por Pitis, los trenes de Recoletos pueden continuar hacia Villalba y Ávila por la vía de ancho ibérico de Chamartín (#664).
- La línea convencional Palencia – Santander (#212), que sale de la alta velocidad de León en Palencia y lleva a Cantabria por Aguilar de Campoo, Reinosa y Torrelavega; el comparador enseña Madrid – Santander, 446,8 km. La alta velocidad de Palencia a Aguilar de Campoo está en obras y figura como proyecto. No sale nada a trazos de ella.
- Las dos líneas del valle del Ebro (#213): la convencional Zaragoza – Castejón – Logroño, que sale de Zaragoza-Delicias, y la convencional Castejón – Pamplona, que sale de ella en Castejón de Ebro; el comparador enseñó primero Madrid – Pamplona, 483,6 km, y Madrid – Logroño, 472,1 km, las dos por Zaragoza. Las continuaciones de Logroño a Miranda de Ebro por Haro y de Pamplona a Altsasu están cargadas. Queda a trazos la línea convencional de Madrid a Zaragoza desde Casetas. Los trenes de Madrid utilizan el enlace del cambiador de Plasencia de Jalón, que llega hasta la aguja de la línea 200. Desde allí siguen por Grisén y su enlace hasta Cabañas de Ebro: 441 km a Pamplona y 429,6 km a Logroño.
- La línea convencional Sevilla – Huelva (#207), que sale de Sevilla-Santa Justa y sigue por la línea de Córdoba hasta la bifurcación Los Naranjos, donde empieza la línea 440 de Adif; el comparador enseña Sevilla – Huelva, 117,0 km, y Madrid – Huelva, 587,2 km. Quedan a trazos, sin incidencia abierta, la convencional de Córdoba a Sevilla desde Los Naranjos y la de Zafra a Huelva desde Huelva-Mercancías. El acceso desde Majarabique tiene [especificación e incidencia de implementación #311](https://github.com/ebotiab/Oniel/issues/311). Sigue pendiente de confirmar el itinerario por la bifurcación San Jerónimo.
- El cambiador de Majarabique (#610) comunica las líneas 010 y 400 para los trenes de Cádiz y los de Huelva con parada en Santa Justa. Queda por documentar la ruta del 02384 hasta San Jerónimo (#311).


**Cercanías.** Lo que más gente usa y lo último en entrar, porque es otro tipo de red y antes hay que decidir cómo se ve:

- [#214](https://github.com/ebotiab/Oniel/issues/214) Diseño: cómo se enseña un núcleo de Cercanías sin saturar el mapa, con Madrid como piloto. De ella saldrán las incidencias de datos, un núcleo por incidencia.

Las PR de datos se pisan en la instantánea y en los recuentos de las pruebas: estas líneas entran de una en una.

## Pendientes menores

La lista [#31](https://github.com/ebotiab/Oniel/issues/31) está cerrada: todos sus puntos están terminados. No quedan pendientes menores en ella.

## `main` protegida: solo entra por PR y con el CI en verde

Activado el 12 de noviembre de 2026 con la protección clásica de rama, por `gh api`. El repositorio es público, así que está disponible en el plan gratuito. Lo que exige:

- **Comprobaciones obligatorias** `Backend` y `Frontend`, los `name:` de los dos trabajos finales de `.github/workflows/ci.yml` (con `app_id` 15368, el de GitHub Actions). Desde #96 esos dos trabajos no prueban nada: resumen a los que sí prueban (el backend, la compilación del visor y los fragmentos de Playwright). Desde la PR #303 ambos incluyen también la integración visor–API con PostgreSQL efímero cuando el cambio la requiere, y rechazan sus fallos, cancelaciones u omisiones indebidas. Los cambios solo en esta hoja de ruta y el historial omiten las pruebas según `.github/scripts/que-cambia.sh`, pero conservan los dos resultados obligatorios. Si se renombra uno de los dos hay que cambiarlo también en la regla, o ninguna PR podrá fusionarse.
- **Pull request obligatoria**, sin aprobaciones (`required_approving_review_count: 0`): no se puede hacer push directo a `main`.
- **Se aplica también a los administradores** (`enforce_admins: true`). Es lo que hace que la regla valga para las sesiones, que actúan con el usuario del propietario: sin esto, `gh pr merge` fusionaría igual con el CI en rojo.
- **Sin exigir la rama al día** (`strict: false`): una PR con el CI en verde se fusiona aunque `main` haya avanzado desde que se abrió. Con varias sesiones en paralelo, `true` añadiría una vuelta de CI por PR.
- Sin force push ni borrado de `main`.

Desde el 12 de noviembre de 2026 el repositorio tiene además activada la fusión automática («Allow auto-merge», `gh api -X PATCH repos/ebotiab/Oniel -f allow_auto_merge=true`). No es parte de la regla ni la relaja: permite marcar una PR con `gh pr merge --squash --auto` para que GitHub la fusione cuando las comprobaciones obligatorias pasen.

Para ver la regla:

```bash
gh api repos/ebotiab/Oniel/branches/main/protection
```

Para cambiarla, repetir el `PUT` con la configuración completa, porque la API sustituye toda la regla:

```bash
gh api -X PUT repos/ebotiab/Oniel/branches/main/protection --input - <<'JSON'
{
  "required_status_checks": { "strict": false, "checks": [{ "context": "Backend", "app_id": 15368 }, { "context": "Frontend", "app_id": 15368 }] },
  "enforce_admins": true,
  "required_pull_request_reviews": { "required_approving_review_count": 0 },
  "restrictions": null,
  "allow_force_pushes": false,
  "allow_deletions": false
}
JSON
```

Para retirarla del todo: `gh api -X DELETE repos/ebotiab/Oniel/branches/main/protection`. Desde la web está en Settings → Branches → regla `main`. Si hace falta fusionar algo con el CI en rojo (un arreglo del propio CI, por ejemplo), lo más limpio es arreglar el CI en la misma PR; retirar la protección y volverla a poner es el último recurso.
