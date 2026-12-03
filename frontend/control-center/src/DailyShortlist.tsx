import { useState } from "react";

type Match = { competency: string; job_evidence: {text: string}[]; candidate_evidence: string[]; candidate_fact_keys: string[] };
type Item = { review_id: number; title: string; company: string; source_url: string; outcome: string;
  functional_fit?: {status: string; role_family: string};
  domain_fit?: {status: string; note: string};
  mandatory_requirements?: {text: string; status: string; basis: string; candidate_fact_keys: string[]}[];
  preferred_qualifications?: string[];
  leadership?: {candidate_scope: string; ownership_evidence: string[]; implementation_evidence: string[]; mandatory_people_management: string[]; decision_authority: string; independent_time: string};
  matches: Match[]; uncertainties: string[]; next_action: string; stale: boolean;
  gaps: {reason: string}[]; domain_requirements: {text: string}[]; requirements_to_verify?: string[];
  location: {workplace: {name: string}; status: string};
  conditions: {evidence: {text: string}[]}; detail_observed_at: string; first_seen_at: string };
export type Shortlist = {items: Item[]; empty_reason: string; generated_at: string;
  review_history?: {id: number; title: string; company: string; source_url: string; action: string}[];
  run: {release?: string; status: string; selected?: number; enrichment_success_rate?: number; detail_http_requests?: number}; };

export default function DailyShortlist({data, refresh}: {data: Shortlist; refresh: () => Promise<void>}) {
  const [limit, setLimit] = useState(5);
  const [busy, setBusy] = useState<number | null>(null);
  const [error, setError] = useState("");
  const act = async (id: number, action: string) => {
    setBusy(id); setError("");
    try {
      const response = await fetch('/api/v1/career-intelligence/shortlist/actions', {
        method: 'POST', headers: {'Content-Type':'application/json'},
        body: JSON.stringify({review_id:id, action})
      });
      if (!response.ok) throw new Error('Review action could not be saved');
      await refresh();
    } catch (e) { setError(String(e)); } finally { setBusy(null); }
  };
  return <section className="ow-card">
    <h2>Opportunities to review</h2>
    <p><strong>{data.run.release === "v3.5" ? "Career Intelligence V3.5 – Competency & Leadership Intelligence" : "Isolated remediation preview"}</strong> · Historical decisions are preserved.</p>
    <p>Run: {data.run.status} · {data.run.selected ?? 0} selected for assessment · Description coverage: {data.run.enrichment_success_rate == null ? 'not measured' : `${Math.round(data.run.enrichment_success_rate * 100)}%`} · Paid API cost: $0</p>
    {data.run.status !== 'succeeded' && <p role="status">Coverage is incomplete. Missing recommendations do not establish that no suitable vacancies exist.</p>}
    {error && <p role="alert">{error}</p>}
    {!data.items.length && <p>{data.empty_reason}</p>}
    {data.items.slice(0,limit).map(item => <article key={item.review_id} className="ow-card">
      <p><strong>{item.outcome}</strong>{item.stale ? ' · Evidence needs refresh' : ''}</p>
      <h3>{item.title}</h3><p>{item.company} · {item.location.workplace.name}</p>
      {/^https:\/\//.test(item.source_url) && <a href={item.source_url} target="_blank" rel="noreferrer">Read source vacancy</a>}
      <p><small>First observed: {item.first_seen_at} · Detail checked: {item.detail_observed_at}</small></p>
      <p><strong>Functional fit:</strong> {item.functional_fit?.status.replaceAll('_',' ') ?? 'Not separated'} · {item.functional_fit?.role_family.replaceAll('_',' ')}</p>
      <p><strong>Domain fit:</strong> {item.domain_fit?.status.replaceAll('_',' ')}. {item.domain_fit?.note}</p>
      <h4>Why it may fit</h4>
      <ul>{item.matches.map(m => <li key={m.competency}><strong>{m.competency.replaceAll('_',' ')}</strong>
        <details><summary>Vacancy and approved experience evidence</summary>
          {m.job_evidence.map((e,i)=><p key={i}>Vacancy: {e.text}</p>)}
          {m.candidate_evidence.map((e,i)=><p key={i}>Experience: {e}</p>)}
          <small>Fact references: {m.candidate_fact_keys.join(', ')}</small>
        </details></li>)}</ul>
      <p>Working conditions: {item.conditions.evidence.map(e=>e.text).join(' · ') || 'Not stated; clarify with employer.'}</p>
      <p><strong>Mandatory requirements:</strong> {item.mandatory_requirements?.filter(r=>r.status==='matched').length ?? 0} supported · {item.mandatory_requirements?.filter(r=>r.status==='unresolved').length ?? 0} unresolved · {item.mandatory_requirements?.filter(r=>r.status==='confirmed_gap').length ?? 0} confirmed gaps.</p>
      {item.requirements_to_verify?.length ? <ul>{item.requirements_to_verify.slice(0,2).map((r,i)=><li key={i}>{r}</li>)}</ul> : !item.mandatory_requirements?.length && <p>Source requirements were not separated reliably; read the full vacancy.</p>}
      <details><summary>Requirements, preferences and unanswered questions</summary><ul>
        {item.mandatory_requirements?.map((r,i)=><li key={`r${i}`}><strong>{r.status.replaceAll('_',' ')}:</strong> {r.text}<p>{r.basis}</p><small>{r.candidate_fact_keys.join(', ')}</small></li>)}
        {item.preferred_qualifications?.map((r,i)=><li key={`p${i}`}>Preferred, not mandatory: {r}</li>)}
        {item.uncertainties.map((u,i)=><li key={`u${i}`}>{u}</li>)}
      </ul></details>
      {item.leadership && <details><summary>Leadership scope and implementation</summary>
        <p>{item.leadership.candidate_scope}</p>
        <p>{item.leadership.decision_authority} {item.leadership.independent_time}</p>
        <ul>{item.leadership.ownership_evidence.map((v,i)=><li key={`o${i}`}>Responsibility: {v}</li>)}
        {item.leadership.implementation_evidence.map((v,i)=><li key={`i${i}`}>Implementation: {v}</li>)}
        {item.leadership.mandatory_people_management.map((v,i)=><li key={`m${i}`}>People management requirement, not established by lateral leadership: {v}</li>)}</ul>
      </details>}
      <p><strong>Next action:</strong> {item.next_action}</p>
      <div className="ow-actions">{['reviewed','investigating','dismissed','applied'].map(a=><button key={a} disabled={busy !== null} onClick={()=>void act(item.review_id,a)}>{a[0].toUpperCase()+a.slice(1)}</button>)}</div>
    </article>)}
    {data.items.length > limit && <button onClick={()=>setLimit(limit+5)}>Show five more ({data.items.length-limit} remaining)</button>}
    {!!data.review_history?.length && <details><summary>Reviewed and in-progress opportunities ({data.review_history.length})</summary><ul>
      {data.review_history.map(h=><li key={h.id}><strong>{h.action}</strong> · {h.company} · {h.title} {/^https:\/\//.test(h.source_url) && <a href={h.source_url} target="_blank" rel="noreferrer">Source vacancy</a>}</li>)}
    </ul></details>}
    <p><small>This is a bounded selection, not complete market coverage. Suggestions support your decision; they do not confirm suitability.</small></p>
  </section>;
}
