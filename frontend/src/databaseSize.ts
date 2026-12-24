import type { DatabaseSize, TableSize } from '@/api/types'

export interface SizeParts {
  largest: TableSize[]
  /** The tables that are not among the largest, together */
  others: { count: number; bytes: number }
  /** What belongs to none of the tables: PostgreSQL's own ones */
  systemBytes: number
}

/** The parts add up to the size of the database, so a total below them is right. */
export function sizeParts(size: DatabaseSize, shown: number): SizeParts {
  const bytesOf = (tables: TableSize[]) => tables.reduce((sum, table) => sum + table.total_bytes, 0)
  const others = size.tables.slice(shown)
  return {
    largest: size.tables.slice(0, shown),
    others: { count: others.length, bytes: bytesOf(others) },
    systemBytes: size.total_bytes - bytesOf(size.tables),
  }
}
