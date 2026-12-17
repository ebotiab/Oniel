import { formatDate, listaEs } from '../app/state'
import type { Operator } from '../data/types'

interface Props {
  ids?: string[]
  partial?: string[]
  operators: Operator[]
  date?: string | null
}

export function TimetableNotice({ ids, partial, operators, date }: Props) {
  if (!ids?.length && !partial?.length) return null
  const nombres = (grupo: string[]) => listaEs(grupo.map((id) => operators.find((o) => o.id === id)?.name ?? id))
  const cuando = date ? ` el ${formatDate(date)}` : ''
  return (
    <p className="nota-horario" data-testid="horario-parcial">
      {ids?.length ? `Horario no disponible para ${nombres(ids)}${cuando}. ` : ''}
      {partial?.length ? `Horario parcial de ${nombres(partial)}${cuando}. La fuente no recoge todos los servicios de esta consulta. ` : ''}
      Los recuentos solo incluyen los horarios disponibles.
    </p>
  )
}
