import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { CostBar } from './CostBar'

const totals: any = { materials: '554.17', labour: '214.74', machine: '62.70', setup: '135.09', adjustments: '0.00', margin: '338.35', shipping: '25.50' }

describe('CostBar', () => {
  it('labels every non-zero category with its value, so colour is never the only cue', () => {
    render(<CostBar totals={totals} />)
    expect(screen.getByText('Materials')).toBeInTheDocument()
    expect(screen.getByText('£554')).toBeInTheDocument()
    expect(screen.queryByText('Adjustments')).not.toBeInTheDocument()
    expect(screen.getByRole('img').getAttribute('aria-label')).toContain('Labour £214.74')
  })
})
