import Link from 'next/link';
import { supabaseAdmin } from '@/lib/supabaseAdmin';
import { isUuid, parseUserSearch, usernamePattern, userUrl } from '@/lib/users';
import ConfirmSubmitButton from '@/components/ConfirmSubmitButton';
import { setUserStatus } from './actions';

export const dynamic = 'force-dynamic';

const LIST_COLUMNS = 'id, username, status, country, created_at, last_active_at';
const RESULTS_LIMIT = 20;
const BANNED_LIMIT = 100;
const BOOKS_SHOWN = 6;
const BOOKS_FOR_REPORTS = 200;

function formatDay(value) {
  if (!value) return '—';
  return new Date(value).toLocaleDateString('es-ES');
}

async function unwrap(query) {
  const { data, error, count } = await query;
  if (error) throw new Error(error.message);
  return { data: data || [], count: count ?? 0 };
}

async function searchUsers(search) {
  const { data } = await unwrap(
    supabaseAdmin()
      .from('profiles')
      .select(LIST_COLUMNS)
      .ilike('username', usernamePattern(search))
      .order('username')
      .limit(RESULTS_LIMIT + 1),
  );
  return { users: data.slice(0, RESULTS_LIMIT), more: data.length > RESULTS_LIMIT };
}

async function loadBanned() {
  const { data } = await unwrap(
    supabaseAdmin().from('profiles').select(LIST_COLUMNS).eq('status', 'banned').order('username').limit(BANNED_LIMIT),
  );
  return data;
}

async function loadUser(id) {
  const supabase = supabaseAdmin();
  const { data: profile, error } = await supabase
    .from('profiles')
    .select(`${LIST_COLUMNS}, role`)
    .eq('id', id)
    .maybeSingle();
  if (error) throw new Error(error.message);
  if (!profile) return null;

  const count = (table, column) =>
    unwrap(supabase.from(table).select(column, { count: 'exact', head: true }).eq(column, id));
  const [books, editions, ratings, reportsSent] = await Promise.all([
    unwrap(
      supabase
        .from('books')
        .select('id, title, author, cover_url, cover_thumb_url, confirmed', { count: 'exact' })
        .eq('added_by', id)
        .order('id', { ascending: false })
        .limit(BOOKS_FOR_REPORTS),
    ),
    count('book_editions', 'added_by'),
    count('ratings', 'user_id'),
    count('content_reports', 'reporter_user_id'),
  ]);

  const bookIds = books.data.map((b) => String(b.id));
  const reportsReceived = bookIds.length
    ? await unwrap(
        supabase
          .from('content_reports')
          .select('id', { count: 'exact', head: true })
          .eq('content_type', 'book')
          .in('content_id', bookIds),
      )
    : { count: 0 };

  return {
    profile,
    books: books.data.slice(0, BOOKS_SHOWN),
    counts: {
      books: books.count,
      editions: editions.count,
      ratings: ratings.count,
      reportsSent: reportsSent.count,
      reportsReceived: reportsReceived.count,
    },
  };
}

function StatusBadge({ status }) {
  const banned = status === 'banned';
  return (
    <span
      className={`inline-flex items-center rounded-full border px-2 py-0.5 text-xs font-medium ${
        banned ? 'border-red-200 bg-red-50 text-red-800' : 'border-green-200 bg-green-50 text-green-800'
      }`}
    >
      {banned ? 'Suspendido' : 'Activo'}
    </span>
  );
}

function UserRow({ user }) {
  return (
    <li>
      <Link
        href={userUrl(user.id)}
        className="flex flex-wrap items-center gap-x-3 gap-y-1 rounded-xl border border-slate-200 bg-white px-4 py-3 shadow-sm hover:border-slate-400"
      >
        <span className="min-w-0 truncate text-sm font-medium text-slate-900">@{user.username}</span>
        <StatusBadge status={user.status} />
        <span className="ml-auto text-xs text-slate-500">
          {user.country || 'Sin país'} · alta {formatDay(user.created_at)}
        </span>
      </Link>
    </li>
  );
}

function Fact({ label, value }) {
  return (
    <div>
      <dt className="text-xs text-slate-500">{label}</dt>
      <dd className="text-sm font-medium tabular-nums text-slate-900">{value}</dd>
    </div>
  );
}

function StatusForm({ profile }) {
  const banned = profile.status === 'banned';
  if (!banned && profile.role === 'admin') {
    return <p className="text-sm text-slate-500">Es administrador: no se puede suspender.</p>;
  }
  return (
    <form action={setUserStatus} className="flex flex-wrap items-center gap-x-4 gap-y-3">
      <input type="hidden" name="id" value={profile.id} />
      <input type="hidden" name="status" value={banned ? 'active' : 'banned'} />
      <p className="min-w-0 flex-1 basis-72 text-sm text-slate-600">
        {banned
          ? 'Al reactivarlo podrá volver a usar la app con normalidad.'
          : 'Al suspenderlo verá «Cuenta suspendida» y no podrá publicar, valorar, cambiar su perfil ni hacer amigos. Podrá escribir a soporte y borrar su cuenta. Recuerda comunicarle el motivo.'}
      </p>
      <ConfirmSubmitButton
        confirmText={banned ? `¿Reactivar a @${profile.username}?` : `¿Suspender a @${profile.username}?`}
        className={`h-10 flex-none rounded-lg px-4 text-sm font-semibold text-white ${
          banned ? 'bg-slate-900 hover:bg-slate-800' : 'bg-red-700 hover:bg-red-800'
        }`}
      >
        {banned ? 'Reactivar' : 'Suspender'}
      </ConfirmSubmitButton>
    </form>
  );
}

function UserCard({ user }) {
  const { profile, counts, books } = user;
  return (
    <section className="mt-6 rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
      <div className="flex flex-wrap items-center gap-2">
        <h2 className="min-w-0 truncate text-lg font-semibold text-slate-900">@{profile.username}</h2>
        <StatusBadge status={profile.status} />
      </div>

      <dl className="mt-4 grid grid-cols-2 gap-x-4 gap-y-3 sm:grid-cols-4">
        <Fact label="País" value={profile.country || '—'} />
        <Fact label="Alta" value={formatDay(profile.created_at)} />
        <Fact label="Última actividad" value={formatDay(profile.last_active_at)} />
        <Fact label="Valoraciones" value={counts.ratings} />
        <Fact label="Libros añadidos" value={counts.books} />
        <Fact label="Ediciones añadidas" value={counts.editions} />
        <Fact label="Reportes sobre sus libros" value={counts.reportsReceived} />
        <Fact label="Reportes que ha enviado" value={counts.reportsSent} />
      </dl>

      {books.length > 0 && (
        <div className="mt-5 border-t border-slate-100 pt-4">
          <h3 className="text-sm font-medium text-slate-900">
            {counts.books > books.length ? `Últimos ${books.length} libros añadidos` : 'Libros añadidos'}
          </h3>
          <ul className="mt-3 grid grid-cols-1 gap-3 sm:grid-cols-2">
            {books.map((book) => (
              <li key={book.id} className="flex gap-3 rounded-lg bg-slate-50 p-3">
                {book.cover_thumb_url || book.cover_url ? (
                  // eslint-disable-next-line @next/next/no-img-element
                  <img
                    src={book.cover_thumb_url || book.cover_url}
                    alt=""
                    className="h-20 w-14 flex-none rounded object-cover"
                  />
                ) : (
                  <div className="flex h-20 w-14 flex-none items-center justify-center rounded bg-slate-200 text-center text-[10px] text-slate-500">
                    Sin portada
                  </div>
                )}
                <div className="min-w-0">
                  <p className="truncate text-sm font-medium text-slate-900">{book.title}</p>
                  <p className="truncate text-sm text-slate-600">{book.author}</p>
                  <p className="mt-0.5 text-xs text-slate-500">
                    #{book.id} ·{' '}
                    {book.confirmed === true ? 'Publicado' : book.confirmed === false ? 'Rechazado' : 'Pendiente'}
                  </p>
                </div>
              </li>
            ))}
          </ul>
        </div>
      )}

      <div className="mt-5 border-t border-slate-100 pt-4">
        <StatusForm profile={profile} />
      </div>
    </section>
  );
}

function UserList({ title, description, users, emptyText }) {
  return (
    <section className="mt-8">
      <h2 className="text-lg font-semibold">{title}</h2>
      {description && <p className="mt-1 text-sm text-slate-500">{description}</p>}
      {users.length === 0 ? (
        <p className="mt-4 rounded-lg border border-dashed border-slate-300 p-8 text-center text-sm text-slate-500">
          {emptyText}
        </p>
      ) : (
        <ul className="mt-4 space-y-2">
          {users.map((user) => (
            <UserRow key={user.id} user={user} />
          ))}
        </ul>
      )}
    </section>
  );
}

export default async function UsuariosPage({ searchParams }) {
  const { q, id, aviso, tipo } = await searchParams;
  const search = parseUserSearch(q);
  const validId = isUuid(id) ? id : null;

  const [user, results, banned] = await Promise.all([
    validId ? loadUser(validId) : null,
    search ? searchUsers(search) : null,
    loadBanned(),
  ]);

  return (
    <main className="mx-auto max-w-5xl px-4 py-8">
      <h1 className="text-xl font-semibold">Usuarios</h1>
      <p className="text-sm text-slate-500">Busca a una persona para ver su ficha, suspenderla o reactivarla.</p>

      {typeof aviso === 'string' && aviso && (
        <div
          role={tipo === 'error' ? 'alert' : 'status'}
          className={`mt-4 rounded-lg border px-4 py-3 text-sm ${
            tipo === 'error' ? 'border-red-200 bg-red-50 text-red-800' : 'border-green-200 bg-green-50 text-green-900'
          }`}
        >
          {aviso}
        </div>
      )}

      <form className="mt-4 flex flex-wrap items-end gap-3 rounded-xl border border-slate-200 bg-white p-4">
        <label className="flex flex-1 basis-64 flex-col gap-1 text-xs font-medium text-slate-600">
          Nombre de usuario
          <input
            name="q"
            defaultValue={search}
            maxLength={60}
            autoComplete="off"
            className="h-10 rounded-lg border border-slate-300 px-3 text-sm font-normal text-slate-900"
          />
        </label>
        <button
          type="submit"
          className="h-10 rounded-lg border border-slate-300 bg-white px-3.5 text-sm font-medium text-slate-700 hover:bg-slate-50"
        >
          Buscar
        </button>
      </form>

      {id && !user && (
        <p className="mt-6 rounded-lg border border-dashed border-slate-300 p-8 text-center text-sm text-slate-500">
          Ese usuario ya no existe.
        </p>
      )}
      {user && <UserCard user={user} />}

      {results && (
        <UserList
          title="Resultados"
          description={results.more ? `Se muestran los primeros ${RESULTS_LIMIT}. Escribe algo más del nombre.` : null}
          users={results.users}
          emptyText={`Nadie con «${search}» en su nombre.`}
        />
      )}

      <UserList
        title={`Suspendidos (${banned.length}${banned.length === BANNED_LIMIT ? '+' : ''})`}
        users={banned}
        emptyText="No hay nadie suspendido."
      />
    </main>
  );
}
