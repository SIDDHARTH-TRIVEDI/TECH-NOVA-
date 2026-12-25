import { useState, type FormEvent } from 'react'
import { Logo, useToast } from '../components/bits'
import { Button, ErrorNote, Input } from '../components/ui'
import { change, useAction } from '../lib/api'
import { useAuth } from '../lib/auth'
import type { Me } from '../lib/types'

export function PasswordForm() {
  const { setUser } = useAuth()
  const toast = useToast()
  const { busy, error, run } = useAction()
  const [mismatch, setMismatch] = useState('')
  const submit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    const form = event.currentTarget
    const data = new FormData(form)
    if (data.get('new') !== data.get('again')) return setMismatch('The two new passwords are different')
    setMismatch('')
    void run(async () => {
      const me = await change<Me>('POST', '/auth/password', { current_password: data.get('current'), new_password: data.get('new') })
      form.reset()
      toast('Password changed. Other sessions were signed out.')
      setUser(me)
    })
  }
  return (
    <form onSubmit={submit} className="grid gap-4">
      <Input label="Current password" name="current" type="password" autoComplete="current-password" required />
      <Input label="New password" name="new" type="password" autoComplete="new-password" required minLength={12} maxLength={128} hint="At least 12 characters. A short sentence works well." />
      <Input label="New password again" name="again" type="password" autoComplete="new-password" required error={mismatch} />
      <ErrorNote error={error} />
      <Button type="submit" variant="primary" busy={busy} className="justify-self-start">Change password</Button>
    </form>
  )
}

export function ChangePassword() {
  const { signOut } = useAuth()
  return (
    <main className="grid min-h-dvh place-items-center p-6">
      <div className="card w-full max-w-md p-7">
        <Logo small />
        <h1 className="mt-6 text-xl font-semibold">Choose your own password</h1>
        <p className="mt-1 mb-6 text-sm text-muted">An administrator set your current one. Change it before you continue.</p>
        <PasswordForm />
        <button type="button" onClick={() => void signOut()} className="mt-5 text-sm text-muted hover:text-ink">Sign out</button>
      </div>
    </main>
  )
}
