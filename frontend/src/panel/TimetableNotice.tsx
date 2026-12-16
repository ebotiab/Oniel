import { formatDate, listaEs } from '../app/state'
import type { Operator } from '../data/types'

interface Props {
  ids?: string[]
  operators: Operator[]
  date?: string | null
}

export function TimetableNotice({ ids, operators, date }: Props) {
  if (!ids?.length) return null
  const nombres = ids.map((id) => operators.find((o) => o.id === id)?.name ?? id)
  return (
    <p className="nota-horario" data-testid="horario-parcial">
      Horario no disponible para {listaEs(nombres)}{date ? ` el ${formatDate(date)}` : ''}. Los recuentos solo incluyen los horarios disponibles.
    </p>
  )
}
