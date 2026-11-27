import { supabaseAdmin } from '@/lib/supabaseAdmin';
import { defaultPrincipal, groupNotes, parseManualMerge } from '@/lib/duplicates';
import ConfirmSubmitButton from '@/components/ConfirmSubmitButton';
import { mergeGroup, dismissGroup, markEditionReviewed, separateEdition } from './actions';

export const dynamic = 'force-dynamic';

function formatDate(value) {
  if (!value) return '—';
  return new Date(value).toLocaleString('es-ES');
}

async function loadData() {
  const supabase = supabaseAdmin();
  const [groupsRes, editionsRes] = await Promise.all([
    supabase.rpc('duplicate_book_groups'),
    supabase.rpc('list_new_editions'),
  ]);
  if (groupsRes.error) throw new Error(groupsRes.error.message);
  if (editionsRes.error) throw new Error(editionsRes.error.message);
  return { groups: groupsRes.data || [], editions: editionsRes.data || [] };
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
              confirmText={`Se fusionarán ${selection.duplicateIds.length} ficha(s) en #${selection.primaryId}. No se puede deshacer.`}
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

function GroupCard({ group }) {
  const books = [...group.books].sort((a, b) => a.id - b.id);
  const principalId = defaultPrincipal(books);
  const { blocking, notes } = groupNotes(group, principalId);
  const bookIds = group.book_ids.join(',');
  const principal = books.find((b) => b.id === principalId) || books[0];

  return (
    <form className="overflow-hidden rounded-xl border border-slate-200 bg-white">
      <input type="hidden" name="bookIds" value={bookIds} />

      <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1 border-b border-slate-100 px-5 py-4">
        <h2 className="text-base font-semibold text-slate-900">{principal.title}</h2>
        <span className="text-sm text-slate-500">
          {principal.author} · {books.length} fichas
        </span>
      </div>

      <div className="overflow-x-auto">
        <table className="w-full min-w-[820px] border-collapse text-sm">
          <thead>
            <tr className="text-left text-xs font-semibold uppercase tracking-wider text-slate-500">
              <th className="px-5 py-2.5">Principal</th>
              <th className="px-2 py-2.5">Incluir</th>
              <th className="px-2 py-2.5">Ficha</th>
              <th className="px-2 py-2.5">ISBN</th>
              <th className="px-2 py-2.5 text-right">Págs</th>
              <th className="px-2 py-2.5 text-right">Lectores</th>
              <th className="px-2 py-2.5 text-right">Valoraciones</th>
              <th className="py-2.5 pl-2 pr-5">Sinopsis</th>
            </tr>
          </thead>
          <tbody>
            {books.map((b) => (
              <tr key={b.id} className="border-t border-slate-100">
                <td className="px-5 py-2">
                  <input
                    type="radio"
                    name="primaryId"
                    value={b.id}
                    defaultChecked={b.id === principalId}
                    aria-label={`Elegir #${b.id} como principal`}
                    className="h-4 w-4 accent-slate-900"
                  />
                </td>
                <td className="px-2 py-2">
                  <input
                    type="checkbox"
                    name="include"
                    value={b.id}
                    defaultChecked
                    aria-label={`Incluir #${b.id} en la fusión`}
                    className="h-4 w-4 accent-slate-900"
                  />
                </td>
                <td className="px-2 py-2">
                  <span className="font-medium text-slate-900">{b.title}</span>{' '}
                  <span className="text-slate-500">#{b.id}</span>
                  {!b.confirmed && <span className="ml-2 text-xs text-amber-700">sin confirmar</span>}
                </td>
                <td className="px-2 py-2 tabular-nums text-slate-600">{b.isbn || '—'}</td>
                <td className="px-2 py-2 text-right tabular-nums">{b.pages ?? '—'}</td>
                <td className="px-2 py-2 text-right tabular-nums">{b.readers}</td>
                <td className="px-2 py-2 text-right tabular-nums">{b.ratings}</td>
                <td className="py-2 pl-2 pr-5 text-slate-600">{b.has_synopsis ? 'Sí' : 'No'}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <div className="flex flex-wrap items-center gap-3 border-t border-slate-100 bg-slate-50 px-5 py-3.5">
        <div
          className={`flex-1 basis-80 space-y-1 text-[13px] leading-[19px] ${
            blocking ? 'text-red-700' : 'text-slate-600'
          }`}
        >
          {notes.map((note) => (
            <p key={note}>{note}</p>
          ))}
          <p className="text-slate-500">
            Deja «Incluir» marcado solo en las fichas que son el mismo libro; el principal siempre entra.
          </p>
        </div>
        <ConfirmSubmitButton
          formAction={dismissGroup}
          confirmText="¿Descartar este grupo? No se volverá a sugerir."
          className="h-10 rounded-lg border border-slate-300 bg-white px-3.5 text-sm font-medium text-slate-700 hover:bg-slate-50"
        >
          No son el mismo libro
        </ConfirmSubmitButton>
        <ConfirmSubmitButton
          formAction={mergeGroup}
          confirmText="Se fusionarán en el principal las fichas marcadas. No se puede deshacer."
          className="h-10 rounded-lg bg-slate-900 px-4 text-sm font-semibold text-white hover:bg-slate-800"
        >
          Fusionar las marcadas
        </ConfirmSubmitButton>
      </div>
    </form>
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
  const { groups, editions } = await loadData();

  return (
    <div className="space-y-6">
      <div className="space-y-1.5">
        <h1 className="text-2xl font-bold text-slate-900">Duplicados</h1>
        <p className="max-w-3xl text-sm leading-[21px] text-slate-600">
          Libros con el mismo título y autor. Marca cuál se queda como principal (su ficha es la que se ve) y
          fusiona. Los demás pasan a ser ediciones suyas: lecturas y valoraciones se mueven al principal y cada
          lector conserva sus páginas.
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

      <ManualMerge keep={keep} merge={merge} />

      <div className="flex flex-wrap gap-2">
        <span className="rounded-full border border-slate-200 bg-white px-3 py-1.5 text-[13px] font-semibold">
          {groups.length} {groups.length === 1 ? 'grupo pendiente' : 'grupos pendientes'}
        </span>
        <span className="rounded-full border border-slate-200 bg-white px-3 py-1.5 text-[13px] text-slate-600">
          {editions.length} {editions.length === 1 ? 'edición nueva' : 'ediciones nuevas'}
        </span>
      </div>

      {groups.length === 0 ? (
        <p className="rounded-xl border border-slate-200 bg-white p-6 text-sm text-slate-500">
          No hay grupos de duplicados pendientes.
        </p>
      ) : (
        <div className="space-y-5">
          {groups.map((group) => (
            <GroupCard key={group.book_ids.join('-')} group={group} />
          ))}
        </div>
      )}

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
