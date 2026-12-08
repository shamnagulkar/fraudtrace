import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'
import { endpoints } from '../api/endpoints'
import { useAuth } from '../auth/AuthContext'
import { Banner, Button, Card, Field, inputClass, Spinner } from '../components/ui'
import { appTime } from '../lib/format'

/** S6 Admin: users. */
export default function AdminUsersPage() {
  const { user: me } = useAuth()
  const qc = useQueryClient()
  const users = useQuery({ queryKey: ['users'], queryFn: endpoints.users })
  const [form, setForm] = useState({ username: '', fullName: '', role: 'INVESTIGATOR', password: '' })
  const create = useMutation({
    mutationFn: () => endpoints.createUser(form),
    onSuccess: () => { setForm({ username: '', fullName: '', role: 'INVESTIGATOR', password: '' }); qc.invalidateQueries({ queryKey: ['users'] }) },
  })
  const toggle = useMutation({
    mutationFn: ({ id, active }: { id: number; active: boolean }) => endpoints.updateUser(id, { active }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['users'] }),
  })
  const submit = (e: FormEvent) => { e.preventDefault(); create.mutate() }

  return (
    <div className="grid gap-4 lg:grid-cols-[2fr_1fr]">
      <Card title="Users">
        {users.isLoading && <Spinner />}
        {users.error && <Banner tone="error">{users.error.message}</Banner>}
        {toggle.error && <Banner tone="error">{toggle.error.message}</Banner>}
        {users.data && (
          <table className="w-full text-left text-sm">
            <thead className="border-b border-slate-200 text-xs uppercase tracking-wide text-slate-500">
              <tr><th className="py-2 pr-3 font-medium">Username</th><th className="pr-3 font-medium">Name</th><th className="pr-3 font-medium">Role</th>
                <th className="pr-3 font-medium">Created</th><th className="pr-3 font-medium">Status</th><th /></tr>
            </thead>
            <tbody>
              {users.data.map((u) => (
                <tr key={u.id} className="border-b border-slate-100">
                  <td className="py-2 pr-3 font-medium">{u.username}</td><td className="pr-3">{u.fullName}</td>
                  <td className="pr-3">{u.role.toLowerCase()}</td><td className="pr-3 text-slate-500">{appTime(u.createdAt)}</td>
                  <td className="pr-3">{u.active ? <span className="text-emerald-700">active</span> : <span className="text-slate-400">disabled</span>}</td>
                  <td className="text-right">
                    {u.id !== me?.id && (
                      <Button variant={u.active ? 'danger' : 'secondary'} onClick={() => toggle.mutate({ id: u.id, active: !u.active })}>
                        {u.active ? 'Disable' : 'Enable'}
                      </Button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </Card>
      <Card title="Add a user">
        <form onSubmit={submit} className="space-y-3">
          <Field label="Username" hint="3–50 characters: a–z 0–9 _ . -">
            <input className={inputClass} value={form.username} onChange={(e) => setForm({ ...form, username: e.target.value })} required />
          </Field>
          <Field label="Full name"><input className={inputClass} value={form.fullName} onChange={(e) => setForm({ ...form, fullName: e.target.value })} required /></Field>
          <Field label="Role">
            <select className={inputClass} value={form.role} onChange={(e) => setForm({ ...form, role: e.target.value })}>
              <option value="INVESTIGATOR">Investigator</option><option value="ADMIN">Admin</option>
            </select>
          </Field>
          <Field label="Initial password" hint="12–72 characters">
            <input className={inputClass} type="password" autoComplete="new-password" value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} required />
          </Field>
          {create.error && <Banner tone="error">{create.error.message}</Banner>}
          <Button variant="primary" type="submit" disabled={create.isPending}>Create user</Button>
        </form>
      </Card>
    </div>
  )
}
