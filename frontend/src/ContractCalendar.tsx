import { useMemo, useState } from "react";
import { ChevronLeft, ChevronRight } from "lucide-react";
import { Link } from "react-router-dom";
import { moneyDate } from "./api";
import { ManualBadge, useManualDates, type DateOrigin } from "./ManualDates";
import type { Deadline } from "./extensionsApi";
import type { ContractRow } from "./PortfolioData";

const monthFormat = new Intl.DateTimeFormat("pt-BR", { month: "long", year: "numeric", timeZone: "UTC" });
const weekdays = ["Dom", "Seg", "Ter", "Qua", "Qui", "Sex", "Sáb"];
const makeDay = (value: Date) => value.toISOString().slice(0, 10);

export default function ContractCalendar({ today, deadlines, contracts, publishedOnly = false }: { today: string; deadlines: Deadline[]; contracts: ContractRow[]; publishedOnly?: boolean }) {
  const [monthOffset, setMonthOffset] = useState(0);
  const [selected, setSelected] = useState(today);
  const reference = new Date(today + "T12:00:00Z");
  const first = new Date(Date.UTC(reference.getUTCFullYear(), reference.getUTCMonth() + monthOffset, 1));
  const year = first.getUTCFullYear();
  const month = first.getUTCMonth();
  const prefix = makeDay(first).slice(0, 7);
  const lastDay = new Date(Date.UTC(year, month + 1, 0)).getUTCDate();
  const events = useMemo(() => [
    ...deadlines.map((item) => ({ id: item.contract_id, code: item.code, date: item.data_limite, label: "Aviso de não renovação", term: false, origem: item.origem, justificativa: item.justificativa })),
    ...contracts.flatMap((contract) => {
      const term = contract.rules.vigencia;
      const date: unknown = publishedOnly
        ? term?.status === "publicado" ? term.value?.data_termino ?? term.value?.end_date : null
        : contract.end_date;
      return typeof date === "string" && /^\d{4}-\d{2}-\d{2}$/.test(date)
        ? [{ id: contract.id, code: contract.code, date, label: "Fim de vigência", term: true }]
        : [];
    }),
  ], [contracts, deadlines, publishedOnly]);
  const selection = selected.startsWith(prefix) ? selected : makeDay(first);
  const visible = events.filter((event) => event.date.startsWith(prefix));
  const onDay = visible.filter((event) => event.date === selection);
  return <section className="card panel workspace-calendar">
    <div className="extension-section-head"><div><h2>{monthFormat.format(first).replace(/^./u, (letter) => letter.toLocaleUpperCase("pt-BR"))}</h2><small className="muted">{visible.length} {visible.length === 1 ? "evento" : "eventos"}</small></div>
      <div className="calendar-controls">
        <button className="icon-btn" type="button" aria-label="Mês anterior" onClick={() => setMonthOffset((offset) => offset - 1)}><ChevronLeft size={17} /></button>
        <button className="icon-btn" type="button" aria-label="Próximo mês" onClick={() => setMonthOffset((offset) => offset + 1)}><ChevronRight size={17} /></button>
      </div>
    </div>
    <div className="calendar-grid">
      {weekdays.map((day) => <small key={day} className="muted">{day}</small>)}
      {Array.from({ length: first.getUTCDay() }, (_, i) => <span key={`pad-${i}`} aria-hidden="true" />)}
      {Array.from({ length: lastDay }, (_, i) => {
        const date = makeDay(new Date(Date.UTC(year, month, i + 1)));
        const count = visible.filter((event) => event.date === date).length;
        return <button key={date} type="button" className={`calendar-day${count ? " has-event" : ""}`}
          aria-current={date === today ? "date" : undefined} aria-pressed={date === selection}
          aria-label={`${moneyDate(date)}${count ? ` · ${count} ${count === 1 ? "evento" : "eventos"}` : ""}`}
          onClick={() => setSelected(date)}>{i + 1}{count > 0 && <span aria-hidden="true">•</span>}</button>;
      })}
    </div>
    <div className="calendar-selection" aria-live="polite"><strong>{moneyDate(selection)}</strong>
      {onDay.length ? onDay.map((event) => <CalendarEvent key={`${event.id}:${event.label}`} event={event} />) : <p className="muted">Nenhum evento nesta data.</p>}
    </div>
  </section>;
}

function CalendarEvent({ event }: { event: DateOrigin & { id: number; code: string; date: string; label: string; term: boolean } }) {
  const dates = useManualDates(event.id, event.term);
  const end = event.term && dates.data?.find((row) => row.campo === "termino_vigencia" && !row.revogado_em && row.valor === event.date);
  return <Link to={`/contratos/${event.id}`}>{event.label} · {event.code}{end || event.origem === "manual" ? <> <ManualBadge justification={end ? end.justificativa : event.justificativa} /></> : null}</Link>;
}
