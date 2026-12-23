# Haro en la copia estática del visor

El 23 de diciembre de 2026, el [visor de producción](https://oniel.vercel.app/linea/logrono-miranda) mostró en móvil y escritorio la reanudación del servicio del 23 de noviembre y del 14 de diciembre. Los dos avisos figuran en el histórico de Logroño–Haro y Haro–Aguja de Haro. La prueba comprueba también el esquema y que el acceso desde la aguja a Miranda no herede los avisos.

**Resultado parcial de [#729](https://github.com/ebotiab/Oniel/issues/729).** En los dos navegadores se impidió el acceso a la API de Oniel. El despliegue de la API de [#770](https://github.com/ebotiab/Oniel/pull/770) falló y su control de Logfire devolvió 1. Sigue pendiente repetir la comprobación completa con la API disponible. Este ensayo no suma recorridos ni kilómetros al último cierre verificado.

Desde la raíz del repositorio con las dependencias de frontend y Chromium de Playwright instalados se puede ejecutar `node inventario/registro/harostatico-20261223/comprobar.cjs`. Escribe actas nuevas y capturas en una carpeta temporal. Las visitas consultan la versión pública del momento. Para contrastar con esta medición se usaron los JSON de `frontend/public/data` del commit `241d2a05c440415260ad55db0465615ac835811b`. El script compara cinco ficheros imprescindibles. Se contrastaron además todas las huellas SHA-256 de las actas guardadas con los ficheros locales de ese commit. Las horas de las actas están en UTC y los milisegundos miden solo la espera hasta el elemento visible en esta prueba.

[Fuentes ferroviarias y comprobación de los trenes](../haro-729/) · [Incidencia del despliegue](https://github.com/ebotiab/Oniel/issues/771)
