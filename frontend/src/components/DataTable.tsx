import React from 'react';
import {
  useReactTable,
  getCoreRowModel,
  getSortedRowModel,
  flexRender,
  type ColumnDef,
  type SortingState,
} from '@tanstack/react-table';

export interface DataTableProps<TData> {
  data: TData[];
  columns: ColumnDef<TData, unknown>[];
  className?: string;
  emptyMessage?: string;
  onRowClick?: (row: TData) => void;
  'data-testid'?: string;
}

export function DataTable<TData>({
  data,
  columns,
  className = '',
  emptyMessage = 'No items found.',
  onRowClick,
  'data-testid': testId = 'data-table',
}: DataTableProps<TData>): React.ReactElement {
  const [sorting, setSorting] = React.useState<SortingState>([]);

  const table = useReactTable({
    data,
    columns,
    state: {
      sorting,
    },
    onSortingChange: setSorting,
    getCoreRowModel: getCoreRowModel(),
    getSortedRowModel: getSortedRowModel(),
  });

  return (
    <div className={`overflow-x-auto border border-rule rounded-[4px] bg-surface ${className}`} data-testid={testId}>
      <table className="w-full text-left text-xs border-collapse">
        <thead>
          {table.getHeaderGroups().map((headerGroup) => (
            <tr key={headerGroup.id} className="border-b border-rule bg-bg/50 text-muted font-mono uppercase tracking-wider text-[11px]">
              {headerGroup.headers.map((header) => {
                const canSort = header.column.getCanSort();
                const isSorted = header.column.getIsSorted();
                const ariaSort =
                  isSorted === 'asc' ? 'ascending' : isSorted === 'desc' ? 'descending' : 'none';

                return (
                  <th
                    key={header.id}
                    scope="col"
                    aria-sort={canSort ? ariaSort : undefined}
                    tabIndex={canSort ? 0 : undefined}
                    onClick={header.column.getToggleSortingHandler()}
                    onKeyDown={(e) => {
                      if (canSort && (e.key === 'Enter' || e.key === ' ')) {
                        e.preventDefault();
                        header.column.toggleSorting();
                      }
                    }}
                    className={`py-2.5 px-3 font-semibold select-none ${
                      canSort ? 'cursor-pointer hover:text-ink focus-visible:outline-none focus-visible:bg-bg/80' : ''
                    }`}
                  >
                    <div className="flex items-center gap-1.5">
                      {header.isPlaceholder
                        ? null
                        : flexRender(header.column.columnDef.header, header.getContext())}
                      {canSort && (
                        <span className="font-mono text-[10px] text-muted/80" aria-hidden="true">
                          {isSorted === 'asc' ? '▲' : isSorted === 'desc' ? '▼' : '⇅'}
                        </span>
                      )}
                    </div>
                  </th>
                );
              })}
            </tr>
          ))}
        </thead>
        <tbody className="divide-y divide-rule font-sans">
          {table.getRowModel().rows.length > 0 ? (
            table.getRowModel().rows.map((row) => (
              <tr
                key={row.id}
                data-testid="table-row"
                tabIndex={onRowClick ? 0 : undefined}
                onClick={() => onRowClick?.(row.original)}
                onKeyDown={(e) => {
                  if (onRowClick && (e.key === 'Enter' || e.key === ' ')) {
                    e.preventDefault();
                    onRowClick(row.original);
                  }
                }}
                className={`hover:bg-bg/40 transition-colors ${
                  onRowClick ? 'cursor-pointer focus-visible:outline-none focus-visible:bg-bg/60' : ''
                }`}
              >
                {row.getVisibleCells().map((cell) => (
                  <td key={cell.id} className="py-2.5 px-3 align-middle text-ink">
                    {flexRender(cell.column.columnDef.cell, cell.getContext())}
                  </td>
                ))}
              </tr>
            ))
          ) : (
            <tr>
              <td
                colSpan={columns.length}
                className="py-6 px-3 text-center text-muted font-mono text-xs italic"
              >
                {emptyMessage}
              </td>
            </tr>
          )}
        </tbody>
      </table>
    </div>
  );
}
