import { Component, type ReactNode } from 'react'
import { Button, Empty } from '../components/ui'

/** Keeps a fault on one page from taking down the whole application. */
export class ErrorBoundary extends Component<{ children: ReactNode }, { failed: boolean }> {
  state = { failed: false }
  static getDerivedStateFromError() {
    return { failed: true }
  }
  render() {
    if (!this.state.failed) return this.props.children
    return <Empty title="This page could not be shown" action={<Button variant="primary" onClick={() => location.reload()}>Reload the page</Button>}>Your saved data is safe. Reload the page, or choose another one from the menu.</Empty>
  }
}
