# Ejecuta las mismas condiciones que los checks obligatorios, inyectando resultados controlados.
require "yaml"
require "open3"

ci = YAML.load_file(".github/workflows/ci.yml", aliases: true)
jobs = ci.fetch("jobs")

def comprobar(condicion, mensaje)
  abort mensaje unless condicion
end

# Los dos trabajos de CI y el refresco de horarios usan la misma versión de PostgreSQL.
gtfs = YAML.load_file(".github/workflows/gtfs.yml", aliases: true)
trabajos = [jobs.fetch("backend-pruebas"), jobs.fetch("integracion-api"), gtfs.fetch("jobs").fetch("refresco")]
imagenes = trabajos.map { |j| j.fetch("services").fetch("postgres").fetch("image") }
comprobar(imagenes.uniq.size == 1, "Las tres comprobaciones deben usar la misma imagen de PostgreSQL.")
comprobar(imagenes.first.scan(/'([^']+postgres:\d+|postgres:\d+)'/).flatten.sort ==
  ["mirror.gcr.io/library/postgres:17", "postgres:17"],
  "PostgreSQL debe proceder de la misma imagen oficial en ambos registros.")

%w[frontend-e2e integracion-api].each do |nombre|
  estrategia = jobs.fetch(nombre).fetch("strategy")
  fragmentos = estrategia.fetch("matrix").fetch("fragmento")
  comprobar(!fragmentos.empty? && fragmentos.sort == (1..fragmentos.size).to_a,
    "Los fragmentos de #{nombre} deben cubrir la matriz desde 1, sin huecos ni duplicados.")
  comprobar(estrategia.fetch("fail-fast") == false, "Un fallo en #{nombre} no debe cancelar otros fragmentos.")
end

pasos = jobs.fetch("frontend-e2e").fetch("steps")
prueba = pasos.find { |p| p["run"]&.start_with?("npx playwright test") }
comprobar(prueba.fetch("run") == 'npx playwright test --shard=${{ matrix.fragmento }}/${{ strategy.job-total }}' &&
  prueba.fetch("env").fetch("ONIEL_E2E_STATIC") == "1",
  "El visor estático debe ejecutar el fragmento de la matriz que le corresponde.")
informe = pasos.find { |p| p["uses"]&.start_with?("actions/upload-artifact@") }
comprobar(informe.fetch("with").fetch("name") == 'playwright-test-results-${{ matrix.fragmento }}',
  "Cada fragmento del visor necesita un informe distinto.")

pasos = jobs.fetch("integracion-api").fetch("steps")
prueba = pasos.find { |p| p["run"] == ".github/scripts/integracion-api.sh" }
comprobar(prueba.fetch("env").fetch("ONIEL_FRAGMENTO_API") == '${{ matrix.fragmento }}/${{ strategy.job-total }}',
  "La integración debe probar el fragmento de la matriz que le corresponde.")
informe = pasos.find { |p| p["uses"]&.start_with?("actions/upload-artifact@") }
comprobar(informe.fetch("with").fetch("name") == 'integracion-api-${{ matrix.fragmento }}',
  "Cada fragmento necesita un informe distinto.")

# Las tres salidas son independientes: tocar la API no repite la batería estática.
{
  "backend/src/oniel/api/main.py" => [true, false, true],
  "backend/uv.lock" => [true, false, true],
  "ty.toml" => [true, false, false],
  "backend/data/raw/horarios.zip" => [true, true, true],
  "backend/src/oniel/export/snapshot.py" => [true, true, true],
  "frontend/src/data/api.ts" => [false, true, true],
  "frontend/e2e/rutas.spec.ts" => [false, true, true],
  "frontend/package-lock.json" => [false, true, true],
  "frontend/public/data/index.json" => [true, true, true],
  "frontend/e2e/fixtures/rutas-paridad.json" => [true, true, true],
  ".github/workflows/ci.yml" => [true, true, true],
  ".github/workflows/gtfs.yml" => [true, true, true],
  ".github/scripts/integracion-api.sh" => [true, true, true],
  "README.md" => [false, false, false],
  "docs/diseno.md" => [false, false, false],
  "AGENTS.md" => [true, false, false],
  "docs/datos.md" => [true, false, false],
  "" => [true, true, true],
}.each do |ruta, valores|
  salida, estado = Open3.capture2("bash", ".github/scripts/que-cambia.sh", stdin_data: "#{ruta}\n")
  esperado = %w[backend frontend integracion].zip(valores).map { |nombre, valor| "#{nombre}=#{valor}\n" }.join
  comprobar(estado.success? && salida == esperado, "Selección incorrecta para #{ruta.inspect}: #{salida}")
end

%w[backend frontend].each do |nombre|
  job = jobs.fetch(nombre)
  comprobar(job.fetch("needs").include?("integracion-api"), "#{nombre} debe esperar a la integración")
  comprobar(job.fetch("if") == "always()", "#{nombre} debe comprobar también fallos y cancelaciones")
  paso = job.fetch("steps").first
  env = paso.fetch("env")
  comprobar(env.fetch("INTEGRACION_APLICA") == '${{ needs.cambios.outputs.integracion }}', "Falta la selección de integración")
  comprobar(env.fetch("INTEGRACION_RESULTADO") == '${{ needs.integracion-api.result }}', "Falta el resultado real de integración")
  # failure incluye errores de importación y del servicio PostgreSQL; skipped puede ser una
  # preparación que impide arrancar el trabajo. Ninguno permite aprobar una PR pertinente.
  %w[success failure cancelled skipped].each do |resultado|
    %w[true false].each do |aplica|
      %w[true false].each do |mitad|
        salida, estado = Open3.capture2e({
          "CAMBIOS" => "success", "APLICA" => mitad,
          "RESULTADOS" => mitad == "true" ? "success" : "skipped",
          "INTEGRACION_APLICA" => aplica, "INTEGRACION_RESULTADO" => resultado,
        }, "bash", "-euo", "pipefail", "-c", paso.fetch("run"))
        permitido = (aplica == "true" && resultado == "success") || (aplica == "false" && resultado == "skipped")
        comprobar(estado.success? == permitido, "#{nombre}: aplica=#{aplica}, resultado=#{resultado}: #{salida}")
      end
    end
  end
  ["failure", "cancelled", "skipped"].each do |preparacion|
    _, estado = Open3.capture2e({"CAMBIOS" => preparacion, "APLICA" => "", "RESULTADOS" => "skipped",
      "INTEGRACION_APLICA" => "", "INTEGRACION_RESULTADO" => "skipped"}, "bash", "-euo", "pipefail", "-c", paso.fetch("run"))
    comprobar(!estado.success?, "#{nombre} aprobó una preparación #{preparacion}")
  end
  puts "#{job.fetch('name')}: bloquea fallo, cancelación, omisión indebida y preparación fallida."
end
puts "Selección de rutas y checks obligatorios comprobados."
