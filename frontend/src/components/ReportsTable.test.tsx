import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'
import { describe, expect, it, vi } from 'vitest'
import type { ReportDto } from '../api/types'
import ReportsTable from './ReportsTable'

const sha = 'a3f1c2d4e5b6978877665544332211009988776655443322110099887766aabb'
const reports: ReportDto[] = [
  { id: 2, caseId: 3, caseRef: 'FT-2026-0003', traceRunId: 7, method: 'FIFO', sha256: sha, reviewed: true, generatedBy: 'inv1', createdAt: '2026-12-08T11:00:00Z' },
  { id: 1, caseId: 3, caseRef: 'FT-2026-0003', traceRunId: 6, method: 'PROPORTIONAL', sha256: sha, reviewed: false, generatedBy: 'inv2', createdAt: '2026-12-08T10:00:00Z' },
]
const table = (onDownload = vi.fn().mockResolvedValue(undefined)) => {
  render(<MemoryRouter><ReportsTable reports={reports} onDownload={onDownload} /></MemoryRouter>)
  return onDownload
}

describe('ReportsTable (S5)', () => {
  it('shows trace run, review status, a short SHA-256 (full on hover) and the case link', () => {
    table()
    const rows = screen.getAllByRole('row').slice(1)
    expect(within(rows[0]).getByText('Reviewed')).toBeInTheDocument()
    expect(within(rows[1]).getByText('NOT REVIEWED')).toBeInTheDocument()
    expect(within(rows[0]).getByText('#7 FIFO')).toBeInTheDocument()
    expect(within(rows[0]).getByText('a3f1c2d4e5b6…')).toHaveAttribute('title', sha)
    expect(within(rows[0]).getByRole('link', { name: 'FT-2026-0003' })).toHaveAttribute('href', '/cases/3?run=7')
  })

  it('downloads the chosen report and shows a refused download', async () => {
    const onDownload = table(vi.fn().mockRejectedValueOnce(new Error('The file of report 1 no longer matches its stored SHA-256')))
    await userEvent.click(screen.getByRole('button', { name: 'Download report 1' }))
    expect(onDownload).toHaveBeenCalledWith(reports[1])
    expect(await screen.findByRole('alert')).toHaveTextContent('no longer matches its stored SHA-256')
  })

  it('says how to make a report when there is none', () => {
    render(<MemoryRouter><ReportsTable reports={[]} onDownload={vi.fn()} /></MemoryRouter>)
    expect(screen.getByText(/No reports yet/)).toBeInTheDocument()
  })
})
