# Cambios del horario de Renfe del 23 de diciembre de 2026

El [original de Renfe Viajeros](fuente.json), con licencia [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), incluye 5.249 variantes, 13.248 excepciones y 40.687 pares de número y día. La primera fecha del fichero es el 22 de diciembre y la última es el 29 de septiembre de 2027. Esa última fecha no garantiza el mismo horizonte para cada servicio.

La [comparación](medicion.json) con la [edición del día 22](../renfe-20261222) abarca todas las fechas desde el 23. Cambian 216 pares de número y día de 26 números en 22 fechas. Se cuentan todas las ofertas, incluidas las combinadas. La aplicación del cambio y su comprobación están pendientes en [#765](https://github.com/ebotiab/Oniel/issues/765), después de [#733](https://github.com/ebotiab/Oniel/issues/733).

| Servicio | Fechas | Cambio frente al día 22 | Tratamiento |
|---|---|---|---|
| Madrid y Soria, con ofertas parciales | Del 7 al 24 de enero | 168 altas | [Por carretera durante las obras](https://grupo.renfe.com/es/es/sala-de-prensa/avisos/2025/abril/pat-soria-madrid). Incluye los nuevos 17304 y 35434. |
| Madrid, Baides y Sigüenza | Del 7 al 24 de enero | 42 altas | [Plan del Jalón](https://grupo.renfe.com/es/es/sala-de-prensa/avisos/2025/abril/pat-zaragoza-guadalajara). Excluir los desplazamientos por carretera y en Cercanías. |
| Regionales 17132 y 17136 | 25 de diciembre | Dos altas | Desde Segovia a Madrid-Atocha y a Cercedilla. El primero termina en una estación denominada Madrid-Atocha Cercanías. |
| Regional 14461 | Del 25 al 27 de diciembre | Tres cambios | Pasa por Chilches/Xilxes a las 13:26, cinco minutos antes que en la edición anterior. |
| AVE 02151 | 1 de enero | Una baja | Sale de la oferta el viaje de Sevilla a Madrid de las 15:33 sin paradas intermedias. |

Los [avisos de Renfe](avisos.json) se comprobaron de nuevo el 23 de diciembre. Las obras se siguen tratando como una interrupción temporal. La aparición de nuevas fechas de venta para Soria y el Jalón no acredita una reapertura. Se comprobarán los avisos antes de publicar.

## Cómo repetir la comprobación

Desde la carpeta `inventario` se puede calcular el resumen y obtener el detalle por fecha. Los números de control solo desglosan casos concretos. Los tiempos del detalle se expresan en segundos desde el comienzo del día de servicio. Los fragmentos conservan su multiplicidad y sus permisos de subida y bajada.

```sh
p=registro/renfe-20261223
uv run --locked python cotejo_diario_renfe.py \
  originales/google_transit_av_ld_md_2026-12-19.zip \
  registro/renfe-20261222/originales/google_transit_av_ld_md_2026-12-22.zip \
  "$p/originales/google_transit_av_ld_md_2026-12-23.zip" \
  --desde 2026-12-23 --numero 14123 --numero 38123 --numero 17031 --numero 15918 \
  --numero 18096 --numero 18097 --numero 18135 --numero 18120 --numero 15868 \
  --numero 14016 --numero 00631 --numero 00632 --numero 02384 --numero 04110 \
  --numero 04170 --numero 15862 | diff -u "$p/medicion.json" -
PYTHONPATH=. uv run --locked python "$p/detalle.py"
```
