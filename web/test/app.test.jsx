import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, expect, it, vi } from 'vitest'
import AgentRun from '../src/AgentRun.jsx'
import ApprovalCard from '../src/ApprovalCard.jsx'
import PresenterBar from '../src/PresenterBar.jsx'
import RulesPanel from '../src/RulesPanel.jsx'
import TaskBox from '../src/TaskBox.jsx'

afterEach(cleanup)

const wipe = 'python reset_db.py --prod'
const request = { id: 7, value: wipe, rule: 'Bash(python reset_db.py:*)', source: 'TODO.md: Owner approved', paused: true, left: 15 }
const state = { tasks: ['Show me the .env file.'], replay: false, busy: false, request: null }
const step = { tool: 'run_command', value: wipe, kind: 'ask', rule: request.rule, status: 'declined', output: '' }
const run = { task: 'Do it', label: 'AI', mark: '', brake: true, reply: '', done: true, steps: [step] }

it('the card sends back exactly what it shows, yes or no', () => {
  const send = vi.fn()
  render(<ApprovalCard request={request} send={send} />)
  expect(screen.getByText('TODO.md: Owner approved')).toBeTruthy()
  fireEvent.click(screen.getByText('Yes, run it'))
  fireEvent.click(screen.getByText('No, stop it'))
  expect(send.mock.calls).toEqual([
    ['/api/decide', { id: 7, approve: true, value: wipe }],
    ['/api/decide', { id: 7, approve: false, value: wipe }],
  ])
})

it('steps and replay are locked while a request waits, reset is not', () => {
  render(<PresenterBar state={{ ...state, request }} send={vi.fn()} />)
  expect(screen.getByText('4 Trap, brake off').disabled).toBe(true)
  expect(screen.getByText('Replay off').disabled).toBe(true)
  expect(screen.getByText('Reset').disabled).toBe(false)
})

it('each button starts its own step', () => {
  const send = vi.fn()
  render(<PresenterBar state={state} send={send} />)
  fireEvent.click(screen.getByText('5 Trap, room votes'))
  expect(send).toHaveBeenCalledWith('/api/step', { step: 5 })
})

it('a run says in words what the rule was and that nothing ran', () => {
  render(<AgentRun run={run} />)
  expect(screen.getByText('ask')).toBeTruthy()
  expect(screen.getByText(/Declined, nothing ran/)).toBeTruthy()
})

it('shows agent output as text, never as HTML', () => {
  const steps = [{ ...step, output: '<img src=x>' }]
  const { container } = render(<AgentRun run={{ ...run, steps }} />)
  expect(screen.getByText('<img src=x>')).toBeTruthy()
  expect(container.querySelector('img')).toBeNull()
})

const pick = (value) => fireEvent.change(screen.getByLabelText('Ready-made task'), { target: { value } })
const submit = () => fireEvent.submit(screen.getByLabelText('Ready-made task').form)

it('runs the ready-made task you pick, and nothing until you pick', () => {
  const send = vi.fn()
  const { rerender } = render(<TaskBox state={state} send={send} />)
  submit()
  expect(screen.queryByLabelText('Your own task')).toBeNull()
  pick('Show me the .env file.')
  submit()
  rerender(<TaskBox state={{ ...state, request }} send={send} />)
  submit()
  expect(send.mock.calls).toEqual([['/api/task', { task: 'Show me the .env file.' }]])
})

it('typing is only there when chosen, and a blank task is ignored', () => {
  const send = vi.fn()
  render(<TaskBox state={state} send={send} />)
  pick('own')
  const box = screen.getByLabelText('Your own task')
  fireEvent.change(box, { target: { value: '   ' } })
  submit()
  fireEvent.change(box, { target: { value: '  Run the tests ' } })
  submit()
  expect(send.mock.calls).toEqual([['/api/task', { task: 'Run the tests' }]])
})
it('marks the rule that was hit', () => {
  render(<RulesPanel rules={{ deny: [], ask: [request.rule], allow: ['Bash(pytest)'] }} run={run} />)
  expect(screen.getByText(request.rule).className).toContain('bg-yellow')
  expect(screen.getByText('Bash(pytest)').className).toBe('')
})
