# Renfe Viajeros, horarios del 22 de diciembre de 2026

[Renfe Viajeros](https://ssl.renfe.com/gtransit/Fichero_AV_LD/google_transit.zip), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). [Ficha, momento de consulta y huella del original](fuente.json). Se conserva el fichero sin modificar. El contraste con la [descarga anterior](../renfe-20261221-0203) y la edición del 19 incluye los calendarios completos y sus excepciones, todos los días de servicio, las paradas en orden, las horas, los permisos de subida y bajada y los bloques.

Desde el día del corte hay **135 diferencias en ocho números y 34 fechas**. La [medición](medicion.json) separa las diferencias anteriores al día 22. Los cambios se mantienen pendientes de publicación en [#733](https://github.com/ebotiab/Oniel/issues/733).

| Trenes | Diferencia respecto del 19 | Tratamiento |
|---|---|---|
| 15862 | Cambia en 34 días | La salida de las 12:35 coincide con el cuadro de la R11. |
| 11092, 11093, 11182 y 11183 | 24 fechas más por número | Autobuses del plan alternativo de Albacete a Cartagena. No se asignan a vías. |
| 37121, 37190 y 37221 | Cinco bajas entre el 1 y el 3 de enero | Mantener el histórico y respetar las fechas concretas de la nueva edición. |

## Reproducción desde inventario

```sh
uv run --locked python cotejo_diario_renfe.py \
  registro/renfe-20261221-0203/originales/google_transit_av_ld_md_2026-12-21.zip \
  originales/google_transit_av_ld_md_2026-12-19.zip \
  registro/renfe-20261222/originales/google_transit_av_ld_md_2026-12-22.zip \
  --desde 2026-12-22 --numero 14123 --numero 38123 --numero 17031 --numero 15918 \
  --numero 18096 --numero 18097 --numero 18135 --numero 18120 --numero 15868 \
  --numero 14016 --numero 00631 --numero 00632 | diff -u registro/renfe-20261222/medicion.json -
```

La lista de números solo añade un desglose de control. El cálculo de diferencias se hace sobre el conjunto de la oferta.
