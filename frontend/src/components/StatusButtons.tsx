import type { Status } from '../api'

const CHOICES: { status: Status; label: string }[] = [
  { status: 'learning', label: '★ Save to study' },
  { status: 'known', label: '✓ I know this' },
  { status: 'ignored', label: 'Ignore' },
]

interface Props {
  status: Status // highlighted; clicking it again goes back to new
  disabled: (choice: Status) => boolean
  onChoose: (choice: Status) => void
}

export default function StatusButtons({ status, disabled, onChoose }: Props) {
  return (
    <div className="status-buttons">
      {CHOICES.map((c) => (
        <button
          key={c.status}
          className={`choice${status === c.status ? ' active' : ''}`}
          aria-pressed={status === c.status}
          disabled={disabled(c.status)}
          onClick={() => onChoose(c.status)}
        >
          {c.label}
        </button>
      ))}
    </div>
  )
}
