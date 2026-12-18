import { useState } from 'react'
import { useStore } from '../store'
import { Button, Card, inputCls } from './ui'

export function ManualEntry() {
  const addManual = useStore((s) => s.addManual)
  const categories = useStore((s) => s.categories)

  const today = new Date().toISOString().slice(0, 10)
  const [date, setDate] = useState(today)
  const [description, setDescription] = useState('')
  const [amount, setAmount] = useState('')
  const [type, setType] = useState<'expense' | 'income'>('expense')
  const [category, setCategory] = useState('auto')
  const [saved, setSaved] = useState(false)

  function submit(e: React.FormEvent) {
    e.preventDefault()
    const value = Number(amount.replace(',', '.'))
    if (!description.trim() || !Number.isFinite(value) || value === 0) return
    const signed = type === 'expense' ? -Math.abs(value) : Math.abs(value)
    addManual({
      date,
      description: description.trim(),
      amount: signed,
      currency: 'EUR',
      category: category === 'auto' ? undefined : category,
    })
    setDescription('')
    setAmount('')
    setCategory('auto')
    setSaved(true)
    setTimeout(() => setSaved(false), 2000)
  }

  return (
    <Card className="p-5">
      <h3 className="card-title mb-3">Aggiungi movimento manuale</h3>
      <form onSubmit={submit} className="grid grid-cols-1 gap-3 sm:grid-cols-2">
        <label className="flex flex-col gap-1 text-sm">
          <span className="text-muted">Data</span>
          <input type="date" value={date} onChange={(e) => setDate(e.target.value)} className={`${inputCls} w-full`} />
        </label>
        <label className="flex flex-col gap-1 text-sm">
          <span className="text-muted">Descrizione</span>
          <input
            type="text"
            value={description}
            onChange={(e) => setDescription(e.target.value)}
            placeholder="es. Spesa Esselunga"
            className={`${inputCls} w-full`}
          />
        </label>
        <label className="flex flex-col gap-1 text-sm">
          <span className="text-muted">Importo (€)</span>
          <input
            type="text"
            inputMode="decimal"
            value={amount}
            onChange={(e) => setAmount(e.target.value)}
            placeholder="0,00"
            className={`${inputCls} w-full tnum`}
          />
        </label>
        <label className="flex flex-col gap-1 text-sm">
          <span className="text-muted">Tipo</span>
          <select value={type} onChange={(e) => setType(e.target.value as 'expense' | 'income')} className={`${inputCls} w-full`}>
            <option value="expense">Uscita</option>
            <option value="income">Entrata</option>
          </select>
        </label>
        <label className="flex flex-col gap-1 text-sm sm:col-span-2">
          <span className="text-muted">Categoria</span>
          <select value={category} onChange={(e) => setCategory(e.target.value)} className={`${inputCls} w-full`}>
            <option value="auto">Automatica</option>
            {categories.map((c) => (
              <option key={c.id} value={c.id}>
                {c.icon} {c.name}
              </option>
            ))}
          </select>
        </label>
        <div className="flex items-center gap-3 sm:col-span-2">
          <Button type="submit">Aggiungi</Button>
          {saved && <span className="text-sm text-positive">Aggiunto ✓</span>}
        </div>
      </form>
    </Card>
  )
}
