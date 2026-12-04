import { supabaseAdmin } from '@/lib/supabaseAdmin';
import { parseManualMerge, METHOD_LABELS, comparisonRows } from '@/lib/duplicates';
import ConfirmSubmitButton from '@/components/ConfirmSubmitButton';
import {
  mergeGroup,
  mergePair,
  dismissPair,
  runAutomerge,
  undoMerge,
  markEditionReviewed,
  separateEdition,
} from './actions';

export const dynamic = 'force-dynamic';

function formatDate(value) {
  if (!value) return '—';
  return new Date(value).toLocaleString('es-ES');
}

async function loadData() {
  const supabase = supabaseAdmin();
  const [autoRes, queueRes, historyRes, editionsRes] = await Promise.all([
    supabase.rpc('run_edition_automerge', { p_apply: false }),
    supabase.rpc('edition_review_queue'),
    supabase.rpc('list_book_merges', { p_limit: 30 }),
    supabase.rpc('list_new_editions'),
  ]);
  for (const res of [autoRes, queueRes, historyRes, editionsRes]) {
    if (res.error) throw new Error(res.error.message);
  }
  return {
    autoGroups: autoRes.data?.groups || [],
    queue: queueRes.data || [],
    history: historyRes.data || [],
    editions: editionsRes.data || [],
  };
}

async function loadManualBooks({ primaryId, duplicateIds }) {
  const supabase = supabaseAdmin();
  const ids = [primaryId, ...duplicateIds];
  const { data, error } = await supabase
    .from('books')
    .select('id, title, author, isbn, isbn13, cover_url')
    .in('id', ids);
  if (error) throw new Error(error.message);
  const found = new Map((data || []).map((b) => [b.id, b]));
  const missing = ids.filter((id) => !found.has(id));
  if (missing.length > 0) {
    return { error: missing.map((id) => `No existe el libro #${id}`).join('. ') + '.' };
  }
  const books = await Promise.all(
    ids.map(async (id) => {
      const [readings, ratings] = await Promise.all([
        supabase.from('reading_progress').select('book_id', { count: 'exact', head: true }).eq('book_id', id),
        supabase.from('ratings').select('book_id', { count: 'exact', head: true }).eq('book_id', id),
      ]);
      if (readings.error) throw new Error(readings.error.message);
      if (ratings.error) throw new Error(ratings.error.message);
      return { ...found.get(id), readings: readings.count ?? 0, ratings: ratings.count ?? 0 };
    }),
  );
  return { books };
}

function ManualBookCard({ book, isPrimary }) {
  return (
    <div
      className={`flex gap-3 rounded-xl border p-3 ${
        isPrimary ? 'border-slate-900 bg-slate-50' : 'border-slate-200 bg-white'
      }`}
    >
      {book.cover_url ? (
        // eslint-disable-next-line @next/next/no-img-element
        <img src={book.cover_url} alt="" className="h-20 w-14 flex-none rounded border border-slate-200 object-cover" />
      ) : (
        <div className="flex h-20 w-14 flex-none items-center justify-center rounded border border-dashed border-slate-300 text-[11px] text-slate-400">
          Sin portada
        </div>
      )}
      <div className="min-w-0 flex-1 space-y-0.5">
        <p className="text-xs font-semibold uppercase tracking-wider text-slate-500">
          {isPrimary ? 'Se queda' : 'Se fusiona'}
        </p>
        <p className="font-semibold text-slate-900">
          {book.title} <span className="font-normal text-slate-500">#{book.id}</span>
        </p>
        <p className="text-sm text-slate-600">{book.author}</p>
        <p className="text-sm text-slate-600">
          ISBN <span className="tabular-nums">{book.isbn13 || book.isbn || '—'}</span> · {book.readings} lectura(s) ·{' '}
          {book.ratings} nota(s)
        </p>
      </div>
    </div>
  );
}

async function ManualMerge({ keep, merge }) {
  const hasInput = Boolean(keep || merge);
  let selection = null;
  let result = null;
  let validationError = null;
  if (hasInput) {
    try {
      selection = parseManualMerge({ keep, merge });
    } catch (e) {
      validationError = e.message;
    }
    if (selection) result = await loadManualBooks(selection);
  }
  const error = validationError || result?.error;
  const books = result?.books;

  return (
    <section className="space-y-3">
      <h2 className="text-lg font-semibold text-slate-900">Fusión manual</h2>
      <p className="max-w-3xl text-sm text-slate-600">
        Para duplicados que no se detectan solos (traducciones, ediciones con otro título). Indica los números de
        libro y revisa las fichas antes de fusionar.
      </p>
      <form className="flex flex-wrap items-end gap-3 rounded-xl border border-slate-200 bg-white p-4">
        <label className="flex basis-40 flex-col gap-1 text-xs font-medium text-slate-600">
          Se queda (nº)
          <input
            name="quedar"
            defaultValue={keep}
            inputMode="numeric"
            className="h-10 rounded-lg border border-slate-300 px-3 text-sm font-normal text-slate-900"
          />
        </label>
        <label className="flex flex-1 basis-64 flex-col gap-1 text-xs font-medium text-slate-600">
          Se fusionan (nº, separados por comas)
          <input
            name="fusionar"
            defaultValue={merge}
            className="h-10 rounded-lg border border-slate-300 px-3 text-sm font-normal text-slate-900"
          />
        </label>
        <button
          type="submit"
          className="h-10 rounded-lg border border-slate-300 bg-white px-3.5 text-sm font-medium text-slate-700 hover:bg-slate-50"
        >
          Revisar
        </button>
      </form>

      {error && (
        <div role="alert" className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800">
          {error}
        </div>
      )}

      {books && selection && (
        <form className="space-y-3 rounded-xl border border-slate-200 bg-white p-4">
          <input type="hidden" name="primaryId" value={selection.primaryId} />
          <input type="hidden" name="bookIds" value={books.map((b) => b.id).join(',')} />
          {selection.duplicateIds.map((id) => (
            <input key={id} type="hidden" name="include" value={id} />
          ))}
          <div className="grid gap-3 md:grid-cols-2">
            {books.map((b) => (
              <ManualBookCard key={b.id} book={b} isPrimary={b.id === selection.primaryId} />
            ))}
          </div>
          <div className="flex justify-end">
            <ConfirmSubmitButton
              formAction={mergeGroup}
              confirmText={`Se fusionarán ${selection.duplicateIds.length} ficha(s) en #${selection.primaryId}. Se podrá deshacer desde el historial.`}
              className="h-10 rounded-lg bg-slate-900 px-4 text-sm font-semibold text-white hover:bg-slate-800"
            >
              Fusionar en #{selection.primaryId}
            </ConfirmSubmitButton>
          </div>
        </form>
      )}
    </section>
  );
}

// Unión automática: lo que haría la pasada ahora mismo (simulacro).
function AutoMergeSection({ groups }) {
  const fichas = groups.reduce((n, g) => n + (g.duplicate_ids?.length || 0), 0);
  return (
    <section className="space-y-3">
      <h2 className="text-lg font-semibold text-slate-900">Unión automática</h2>
      <p className="max-w-3xl text-sm text-slate-600">
        Solo entran los casos seguros: mismo título y mismo autor (o mismo ISBN), todas las fichas confirmadas, sin
        estuches ni colecciones, páginas compatibles y nadie con dos lecturas abiertas. Cada unión queda en el
        historial y se puede deshacer.
      </p>
      {groups.length === 0 ? (
        <p className="rounded-xl border border-slate-200 bg-white p-6 text-sm text-slate-500">
          Ahora mismo no hay nada que unir solo.
        </p>
      ) : (
        <div className="overflow-hidden rounded-xl border border-slate-200 bg-white">
          <ul className="divide-y divide-slate-100">
            {groups.map((g) => (
              <li key={g.primary_id} className="px-5 py-3 text-sm">
                {g.books.map((b, i) => (
                  <span key={b.id} className={i === 0 ? 'font-semibold text-slate-900' : 'text-slate-600'}>
                    {i > 0 && <span className="px-1.5 text-slate-400">←</span>}
                    {b.title} <span className="font-normal text-slate-500">#{b.id}</span>
                    <span className="font-normal text-slate-400">
                      {' '}
                      ({b.pages ?? '—'} págs · {b.readers} lector/es)
                    </span>
                  </span>
                ))}
                <span className="ml-2 text-slate-500">· {g.books[0]?.author}</span>
              </li>
            ))}
          </ul>
          <form className="flex flex-wrap items-center justify-between gap-3 border-t border-slate-100 bg-slate-50 px-5 py-3.5">
            <p className="text-[13px] text-slate-600">
              {groups.length} grupo(s): {fichas} ficha(s) pasarán a ser ediciones de la primera de su fila.
            </p>
            <ConfirmSubmitButton
              formAction={runAutomerge}
              confirmText={`Se unirán ${groups.length} grupo(s). Cada unión se podrá deshacer desde el historial. ¿Continuar?`}
              className="h-10 rounded-lg bg-slate-900 px-4 text-sm font-semibold text-white hover:bg-slate-800"
            >
              Unir ahora
            </ConfirmSubmitButton>
          </form>
        </div>
      )}
    </section>
  );
}

// Cabecera de cada ficha en la comparación: portada grande y número.
function PairHeader({ book, suggested }) {
  const cover = book.cover_large_url || book.cover_url;
  return (
    <th scope="col" className={`w-[38%] p-3 text-left align-top font-normal ${suggested ? 'bg-slate-50' : ''}`}>
      <div className="flex gap-3">
        {cover ? (
          // eslint-disable-next-line @next/next/no-img-element
          <img src={cover} alt={`Portada de ${book.title}`} className="h-36 w-24 flex-none rounded border border-slate-200 object-cover" />
        ) : (
          <div className="flex h-36 w-24 flex-none items-center justify-center rounded border border-dashed border-slate-300 text-[11px] text-slate-400">
            Sin portada
          </div>
        )}
        <div className="min-w-0 space-y-1">
          <p className="text-xs font-semibold uppercase tracking-wider text-slate-500">Libro #{book.id}</p>
          {suggested && (
            <p className="inline-block rounded-full bg-slate-900 px-2 py-0.5 text-[11px] font-semibold text-white">
              Se sugiere conservar
            </p>
          )}
          {book.affiliate_url && (
            <p>
              <a href={book.affiliate_url} target="_blank" rel="noreferrer" className="text-xs text-slate-500 underline hover:text-slate-800">
                Ver en Amazon
              </a>
            </p>
          )}
        </div>
      </div>
    </th>
  );
}

// Tabla lado a lado: lo que no coincide va resaltado.
function PairComparison({ a, b, suggested }) {
  const rows = comparisonRows(a, b);
  const synopsis = [a, b].some((x) => x.synopsis);
  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[640px] border-collapse text-sm">
        <thead>
          <tr className="border-b border-slate-100">
            <th scope="col" className="w-[24%] p-3" />
            <PairHeader book={a} suggested={suggested === a.id} />
            <PairHeader book={b} suggested={suggested === b.id} />
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.label} className={`border-t border-slate-100 ${r.differs ? 'bg-amber-50' : ''}`}>
              <th scope="row" className="px-3 py-1.5 text-left text-xs font-medium text-slate-500">
                {r.label}
                {r.differs && <span className="ml-1.5 text-amber-700">≠</span>}
              </th>
              <td className={`px-3 py-1.5 ${r.label === 'Título' ? 'font-semibold text-slate-900' : 'text-slate-700'} ${r.info ? 'tabular-nums' : ''}`}>
                {r.a}
              </td>
              <td className={`px-3 py-1.5 ${r.label === 'Título' ? 'font-semibold text-slate-900' : 'text-slate-700'} ${r.info ? 'tabular-nums' : ''}`}>
                {r.b}
              </td>
            </tr>
          ))}
          {synopsis && (
            <tr className="border-t border-slate-100 align-top">
              <th scope="row" className="px-3 py-1.5 text-left text-xs font-medium text-slate-500">Sinopsis</th>
              {[a, b].map((x) => (
                <td key={x.id} className="px-3 py-1.5 text-xs leading-[18px] text-slate-600">
                  {x.synopsis ? (
                    <details>
                      <summary className="cursor-pointer">{x.synopsis.slice(0, 90)}…</summary>
                      <p className="mt-1">{x.synopsis}</p>
                    </details>
                  ) : (
                    '—'
                  )}
                </td>
              ))}
            </tr>
          )}
        </tbody>
      </table>
    </div>
  );
}

// Una pareja dudosa: un clic para unir (se queda el sugerido u otro) o descartar.
function ReviewCard({ item }) {
  const [a, b] = item.books;
  const suggested = item.suggested_primary;
  const other = suggested === a.id ? b : a;
  const keep = suggested === a.id ? a : b;
  const pair = item.book_ids.join(',');
  const blocked = item.open_reading_users > 0;
  const reasons = JSON.stringify(item.reasons || []);

  return (
    <div className="overflow-hidden rounded-xl border border-slate-200 bg-white">
      <PairComparison a={a} b={b} suggested={suggested} />
      <div className="flex flex-wrap items-center gap-3 border-t border-slate-100 bg-slate-50 px-4 py-3">
        <div className="flex-1 basis-80 space-y-0.5 text-[13px] leading-[19px]">
          <p className="text-slate-700">
            <span className="font-medium">Se parecen:</span> {(item.signals || []).join(' · ') || '—'}
          </p>
          <p className="text-amber-800">
            <span className="font-medium">Por qué no se une solo:</span> {(item.reasons || []).join(' · ')}
          </p>
          {blocked && (
            <p className="text-red-700">
              {item.open_reading_users} lector(es) tienen las dos abiertas: hay que resolverlo antes de unir.
            </p>
          )}
        </div>
        {/* Un formulario por botón: el valor del botón pulsado no llega a la acción del servidor. */}
        <form>
          <input type="hidden" name="pair" value={pair} />
          <ConfirmSubmitButton
            formAction={dismissPair}
            confirmText="¿No son el mismo libro? No se volverá a proponer."
            className="h-10 rounded-lg border border-slate-300 bg-white px-3.5 text-sm font-medium text-slate-700 hover:bg-slate-50"
          >
            No son el mismo libro
          </ConfirmSubmitButton>
        </form>
        {[other, keep].map((book) => (
          <form key={book.id}>
            <input type="hidden" name="pair" value={pair} />
            <input type="hidden" name="primaryId" value={book.id} />
            <input type="hidden" name="reasons" value={reasons} />
            <button
              type="submit"
              formAction={mergePair}
              disabled={blocked}
              className={
                book.id === keep.id
                  ? 'h-10 rounded-lg bg-slate-900 px-4 text-sm font-semibold text-white hover:bg-slate-800 disabled:opacity-40'
                  : 'h-10 rounded-lg border border-slate-300 bg-white px-3.5 text-sm font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-40'
              }
            >
              Unir (se queda #{book.id})
            </button>
          </form>
        ))}
      </div>
    </div>
  );
}

function HistorySection({ history }) {
  return (
    <section className="space-y-3 pt-4">
      <h2 className="text-lg font-semibold text-slate-900">Historial de uniones</h2>
      <p className="max-w-3xl text-sm text-slate-600">
        Todas las uniones desde que existe el registro. «Deshacer» devuelve las fichas, lecturas, valoraciones y
        reportes a como estaban; lo que los lectores hayan hecho después en el libro que se quedó, se queda allí.
        Las uniones anteriores al registro no se pueden deshacer desde aquí.
      </p>
      {history.length === 0 ? (
        <p className="rounded-xl border border-slate-200 bg-white p-6 text-sm text-slate-500">Todavía no hay uniones registradas.</p>
      ) : (
        <div className="overflow-x-auto rounded-xl border border-slate-200 bg-white">
          <table className="w-full min-w-[760px] border-collapse text-sm">
            <thead>
              <tr className="text-left text-xs font-semibold uppercase tracking-wider text-slate-500">
                <th className="px-5 py-2.5">Fecha</th>
                <th className="px-2 py-2.5">Tipo</th>
                <th className="px-2 py-2.5">Se quedó</th>
                <th className="px-2 py-2.5">Se unieron</th>
                <th className="py-2.5 pl-2 pr-5 text-right"> </th>
              </tr>
            </thead>
            <tbody>
              {history.map((h) => {
                const byId = new Map((h.books || []).map((b) => [Number(b.id), b]));
                const primary = byId.get(Number(h.primary_book_id));
                return (
                  <tr key={h.id} className="border-t border-slate-100 align-top">
                    <td className="px-5 py-2 text-slate-600">{formatDate(h.merged_at)}</td>
                    <td className="px-2 py-2 text-slate-600">{METHOD_LABELS[h.method] || h.method}</td>
                    <td className="px-2 py-2">
                      <span className="font-medium text-slate-900">{primary?.title || '—'}</span>{' '}
                      <span className="text-slate-500">#{h.primary_book_id}</span>
                    </td>
                    <td className="px-2 py-2 text-slate-600">
                      {(h.duplicate_ids || []).map((id) => `#${id}`).join(', ')}
                    </td>
                    <td className="py-2 pl-2 pr-5 text-right">
                      {h.undone_at ? (
                        <span className="text-xs text-slate-500">Deshecha {formatDate(h.undone_at)}</span>
                      ) : (
                        <form>
                          <input type="hidden" name="logId" value={h.id} />
                          <ConfirmSubmitButton
                            formAction={undoMerge}
                            confirmText="Se separarán otra vez estas fichas y no se volverán a proponer. ¿Deshacer la unión?"
                            className="h-9 rounded-lg border border-slate-300 bg-white px-3 text-sm font-medium text-slate-700 hover:bg-slate-50"
                          >
                            Deshacer
                          </ConfirmSubmitButton>
                        </form>
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}

function EditionCard({ edition }) {
  return (
    <div className="rounded-xl border border-slate-200 bg-white p-4">
      <div className="flex gap-4">
        {edition.cover_url ? (
          // eslint-disable-next-line @next/next/no-img-element
          <img
            src={edition.cover_url}
            alt=""
            className="h-24 w-16 flex-none rounded border border-slate-200 object-cover"
          />
        ) : (
          <div className="flex h-24 w-16 flex-none items-center justify-center rounded border border-dashed border-slate-300 text-[11px] text-slate-400">
            Sin portada
          </div>
        )}
        <div className="min-w-0 flex-1 space-y-1">
          <p className="font-semibold text-slate-900">
            {edition.book_title} <span className="font-normal text-slate-500">#{edition.book_id}</span>
          </p>
          <p className="text-sm text-slate-600">{edition.book_author}</p>
          <p className="text-sm text-slate-600">
            ISBN <span className="tabular-nums">{edition.isbn || '—'}</span> · {edition.pages ?? '—'} págs ·{' '}
            {edition.readers} lector(es)
          </p>
          <p className="text-xs text-slate-500">
            Añadida por {edition.added_by_username || 'usuario desconocido'} · {formatDate(edition.created_at)}
          </p>
        </div>
        <form className="flex-none">
          <input type="hidden" name="editionId" value={edition.id} />
          <button
            type="submit"
            formAction={markEditionReviewed}
            className="h-10 rounded-lg bg-slate-900 px-4 text-sm font-semibold text-white hover:bg-slate-800"
          >
            Correcta
          </button>
        </form>
      </div>

      <details className="mt-3 border-t border-slate-100 pt-3">
        <summary className="cursor-pointer text-sm font-medium text-slate-600 hover:text-slate-900">Separar</summary>
        <form className="mt-3 flex flex-wrap items-end gap-3">
          <input type="hidden" name="editionId" value={edition.id} />
          <label className="flex flex-1 basis-56 flex-col gap-1 text-xs font-medium text-slate-600">
            Título
            <input
              name="title"
              defaultValue={edition.book_title}
              required
              className="h-10 rounded-lg border border-slate-300 px-3 text-sm font-normal text-slate-900"
            />
          </label>
          <label className="flex flex-1 basis-56 flex-col gap-1 text-xs font-medium text-slate-600">
            Autor
            <input
              name="author"
              defaultValue={edition.book_author}
              required
              className="h-10 rounded-lg border border-slate-300 px-3 text-sm font-normal text-slate-900"
            />
          </label>
          <ConfirmSubmitButton
            formAction={separateEdition}
            confirmText="Se creará un libro nuevo con esta edición y las lecturas de esta edición se moverán a él. ¿Continuar?"
            className="h-10 rounded-lg border border-slate-300 bg-white px-3.5 text-sm font-medium text-slate-700 hover:bg-slate-50"
          >
            Separar en un libro nuevo
          </ConfirmSubmitButton>
        </form>
      </details>
    </div>
  );
}

export default async function DuplicadosPage({ searchParams }) {
  const params = await searchParams;
  const aviso = typeof params?.aviso === 'string' ? params.aviso : null;
  const isOk = params?.tipo === 'ok';
  const keep = typeof params?.quedar === 'string' ? params.quedar : '';
  const merge = typeof params?.fusionar === 'string' ? params.fusionar : '';
  const { autoGroups, queue, history, editions } = await loadData();

  return (
    <div className="space-y-6">
      <div className="space-y-1.5">
        <h1 className="text-2xl font-bold text-slate-900">Duplicados</h1>
        <p className="max-w-3xl text-sm leading-[21px] text-slate-600">
          Libros repetidos que pasan a ser ediciones de una misma obra. Los casos seguros se unen solos; los
          dudosos esperan aquí a un clic. Al unir, lecturas y valoraciones se mueven al libro que se queda y cada
          lector conserva sus páginas. Toda unión se puede deshacer desde el historial.
        </p>
      </div>

      {aviso && (
        <div
          role={isOk ? 'status' : 'alert'}
          className={`rounded-lg border px-4 py-3 text-sm ${
            isOk ? 'border-green-200 bg-green-50 text-green-800' : 'border-red-200 bg-red-50 text-red-800'
          }`}
        >
          {aviso}
        </div>
      )}

      <div className="flex flex-wrap gap-2">
        <span className="rounded-full border border-slate-200 bg-white px-3 py-1.5 text-[13px] font-semibold">
          {autoGroups.length} para unir solos
        </span>
        <span className="rounded-full border border-slate-200 bg-white px-3 py-1.5 text-[13px] font-semibold">
          {queue.length} {queue.length === 1 ? 'pareja por revisar' : 'parejas por revisar'}
        </span>
        <span className="rounded-full border border-slate-200 bg-white px-3 py-1.5 text-[13px] text-slate-600">
          {editions.length} {editions.length === 1 ? 'edición nueva' : 'ediciones nuevas'}
        </span>
      </div>

      <AutoMergeSection groups={autoGroups} />

      <section className="space-y-3">
        <h2 className="text-lg font-semibold text-slate-900">Para revisar</h2>
        <p className="max-w-3xl text-sm text-slate-600">
          Parejas que se parecen pero no son seguras (otro tomo de la saga, otro autor, títulos distintos, páginas
          muy distintas…). Cada pareja se ve lado a lado; lo que no coincide va en amarillo. Se sugiere conservar el
          libro con más lectores.
        </p>
        {queue.length === 0 ? (
          <p className="rounded-xl border border-slate-200 bg-white p-6 text-sm text-slate-500">
            No hay parejas pendientes de revisar.
          </p>
        ) : (
          <div className="space-y-4">
            {queue.map((item) => (
              <ReviewCard key={item.book_ids.join('-')} item={item} />
            ))}
          </div>
        )}
      </section>

      <ManualMerge keep={keep} merge={merge} />

      <HistorySection history={history} />

      <section className="space-y-3 pt-4">
        <h2 className="text-lg font-semibold text-slate-900">Ediciones nuevas</h2>
        <p className="max-w-3xl text-sm text-slate-600">
          Ediciones que los usuarios han añadido a un libro existente. «Correcta» la da por revisada; «Separar»
          la convierte en un libro aparte si el ISBN no correspondía a ese libro.
        </p>
        {editions.length === 0 ? (
          <p className="rounded-xl border border-slate-200 bg-white p-6 text-sm text-slate-500">
            No hay ediciones nuevas por revisar.
          </p>
        ) : (
          <div className="space-y-3">
            {editions.map((edition) => (
              <EditionCard key={edition.id} edition={edition} />
            ))}
          </div>
        )}
      </section>
    </div>
  );
}
