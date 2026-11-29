import type { ReactNode } from 'react'
import type { Lookup, Segment } from '../api'

/** Claude's explanation of a word, in titled sections. */
export default function Explanation({ lookup, segment }: { lookup: Lookup; segment: Segment }) {
  // Status comes from the reader's data; Claude's lemma may differ from Kiwi's (then it's new to us).
  const status = segment.lemmas?.find((l) => l.lemma === lookup.lemma && l.pos === lookup.pos)?.status ?? 'new'
  return (
    <div className="explanation">
      <p className="lemma-line">
        <strong lang="ko">{lookup.lemma}</strong>
        {lookup.hanja && <span lang="ko"> ({lookup.hanja})</span>}
        <span className="muted"> · {lookup.pos} · </span>
        <span className={`badge badge-${status}`}>{status}</span>
      </p>

      <Section title="In this sentence">
        <p>{lookup.meaning_in_context}</p>
      </Section>

      <Section title="Meaning">
        <p className="meaning">{lookup.meaning}</p>
        <p lang="ko">
          <span className="inline-label">한국어 뜻</span> {lookup.definition_ko}
        </p>
      </Section>

      {lookup.grammar.length > 0 && (
        <Section title="Grammar">
          <dl className="grammar">
            {lookup.grammar.map((g, i) => (
              <div key={i}>
                <dt lang="ko">
                  {g.part}
                  {g.pattern !== g.part && <span className="muted"> ({g.pattern})</span>}
                </dt>
                <dd>{g.explanation}</dd>
              </div>
            ))}
          </dl>
        </Section>
      )}

      <Section title="Example">
        <p lang="ko">{lookup.example.ko}</p>
        <p className="muted">{lookup.example.en}</p>
      </Section>

      {lookup.notes && (
        <Section title="Notes">
          <p>{lookup.notes}</p>
        </Section>
      )}
    </div>
  )
}

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="popup-section">
      <h3>{title}</h3>
      {children}
    </section>
  )
}
