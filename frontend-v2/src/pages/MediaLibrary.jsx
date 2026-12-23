import { useState, useEffect, useMemo } from 'react'
import { Link } from 'react-router-dom'

import {
  Library,
  Headphones,
  Video,
  AudioWaveform,
  Search,
  LayoutGrid,
  List,
  Download,
  Trash2,
  Play,
  RefreshCw,
  LoaderCircle,
  Plus,
  FolderOpen
} from 'lucide-react'

import {
  getPodcasts,
  getAudioUrl,
  deletePodcast
} from '../services/api'

const panel =
  'rounded-2xl border border-zinc-800 bg-zinc-900/60 p-5'

const button =
  'inline-flex items-center justify-center gap-2 ' +
  'rounded-xl border border-zinc-700 px-3 py-2 ' +
  'text-sm hover:border-violet-500'

function formatDuration(seconds) {
  if (!Number.isFinite(seconds) || seconds <= 0) {
    return '—'
  }

  const minutes = Math.floor(seconds / 60)
  const remaining = Math.floor(seconds % 60)

  return `${minutes}:${String(remaining).padStart(2, '0')}`
}

function formatDate(value) {
  if (!value) return 'Unknown date'

  const date = new Date(value)

  if (Number.isNaN(date.getTime())) {
    return 'Unknown date'
  }

  return date.toLocaleDateString()
}

export default function MediaLibrary() {
  const [items, setItems] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [search, setSearch] = useState('')
  const [filter, setFilter] = useState('All Media')
  const [sort, setSort] = useState('Newest First')
  const [view, setView] = useState('grid')
  const [deleting, setDeleting] = useState(null)

  async function loadLibrary() {
    setLoading(true)
    setError('')

    try {
      const data = await getPodcasts()

      const records = Array.isArray(data)
        ? data
        : data.podcasts || []

      setItems(records)

    } catch {
      setError('Unable to load your media library.')
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    loadLibrary()
  }, [])

  const audioCount = items.filter(
    item => item.audio_available === true
  ).length

  const videoCount = items.filter(
    item =>
      item.video_available === true ||
      item.animated_video_available === true
  ).length

  const filtered = useMemo(() => {
    const query = search.trim().toLowerCase()

    const result = items.filter(item => {
      const text = [
        item.title,
        item.document_name
      ].filter(Boolean).join(' ').toLowerCase()

      if (!text.includes(query)) return false

      if (filter === 'Audio') {
        return item.audio_available === true
      }

      if (filter === 'Video') {
        return (
          item.video_available === true ||
          item.animated_video_available === true
        )
      }

      return true
    })

    result.sort((a, b) => {
      if (sort === 'Title A–Z') {
        return (a.title || '').localeCompare(b.title || '')
      }

      const first = Date.parse(a.created_at) || 0
      const second = Date.parse(b.created_at) || 0

      return sort === 'Oldest First'
        ? first - second
        : second - first
    })

    return result

  }, [items, search, filter, sort])

  async function handleDelete(item) {
    if (deleting) return

    if (!window.confirm(
      `Delete "${item.title || 'this podcast'}" and its associated media permanently?`
    )) return

    setDeleting(item.id)
    setError('')

    try {
      await deletePodcast(item.id)

      setItems(current =>
        current.filter(record => record.id !== item.id)
      )

    } catch {
      setError('Unable to delete the selected podcast.')
    } finally {
      setDeleting(null)
    }
  }

  const statistics = [
    {
      label: 'Podcast Records',
      value: items.length,
      icon: Library,
      color: 'text-violet-400'
    },
    {
      label: 'Available Audio',
      value: audioCount,
      icon: Headphones,
      color: 'text-blue-400'
    },
    {
      label: 'Reported Videos',
      value: videoCount,
      icon: Video,
      color: 'text-emerald-400'
    }
  ]

  return (
    <div className="space-y-8">

      <div className="flex flex-wrap items-center
        justify-between gap-4">

        <div>
          <div className="mb-3 flex items-center gap-3">
            <Library
              size={36}
              className="text-violet-400"
            />

            <h1 className="text-3xl font-bold">
              Media Library
            </h1>
          </div>

          <p className="text-zinc-400">
            All your creations, in one place.
          </p>
        </div>

        <Link
          to="/create"
          className="inline-flex items-center gap-2
            rounded-xl bg-violet-600 px-5 py-3
            font-medium hover:bg-violet-500"
        >
          <Plus size={20}/>
          Create Podcast
        </Link>

      </div>

      <section className="grid gap-4 sm:grid-cols-3">

        {statistics.map(
          ({ label, value, icon: Icon, color }) => (
            <div key={label} className={panel}>

              <Icon className={`mb-4 ${color}`}/>

              <p className="text-sm text-zinc-400">
                {label}
              </p>

              <p className="mt-2 text-3xl font-bold">
                {loading || error ? '—' : value}
              </p>

            </div>
          )
        )}

      </section>

      <section className={`${panel} space-y-5`}>

        <div className="flex flex-wrap items-center gap-3">

          <div className="flex min-w-0 flex-1
            items-center gap-3 rounded-xl border
            border-zinc-700 bg-zinc-950 px-4 py-3">

            <Search
              size={20}
              className="shrink-0 text-zinc-500"
            />

            <input
              aria-label="Search media library"
              value={search}
              onChange={e => setSearch(e.target.value)}
              placeholder="Search your creations..."
              className="min-w-0 w-full bg-transparent
                outline-none"
            />

          </div>

          <button
            type="button"
            aria-label="Grid view"
            aria-pressed={view === 'grid'}
            onClick={() => setView('grid')}
            className={`${button} ${
              view === 'grid'
                ? 'bg-violet-500/15 text-violet-400'
                : ''
            }`}
          >
            <LayoutGrid size={20}/>
          </button>

          <button
            type="button"
            aria-label="List view"
            aria-pressed={view === 'list'}
            onClick={() => setView('list')}
            className={`${button} ${
              view === 'list'
                ? 'bg-violet-500/15 text-violet-400'
                : ''
            }`}
          >
            <List size={20}/>
          </button>

          <button
            type="button"
            aria-label="Refresh library"
            disabled={loading || Boolean(deleting)}
            onClick={loadLibrary}
            className={button}
          >
            <RefreshCw
              size={20}
              className={loading ? 'animate-spin' : ''}
            />
          </button>

        </div>

        <div className="flex flex-wrap items-center
          justify-between gap-4">

          <div className="flex flex-wrap gap-2">

            {['All Media', 'Audio', 'Video'].map(item => (
              <button
                key={item}
                type="button"
                aria-pressed={filter === item}
                onClick={() => setFilter(item)}
                className={`rounded-xl px-4 py-2 text-sm ${
                  filter === item
                    ? 'bg-violet-600 text-white'
                    : 'bg-zinc-800 text-zinc-400'
                }`}
              >
                {item}
              </button>
            ))}

          </div>

          <select
            aria-label="Sort media"
            value={sort}
            onChange={e => setSort(e.target.value)}
            className="rounded-xl border border-zinc-700
              bg-zinc-950 px-4 py-2 text-sm"
          >
            <option>Newest First</option>
            <option>Oldest First</option>
            <option>Title A–Z</option>
          </select>

        </div>

      </section>

      {error && (
        <div role="alert" className="rounded-xl
          border border-red-900 bg-red-500/5
          p-4 text-sm text-red-400">
          {error}
        </div>
      )}

      {loading ? (

        <div className="flex min-h-64 flex-col
          items-center justify-center gap-4">

          <LoaderCircle
            size={40}
            className="animate-spin text-violet-400"
          />

          <p className="text-zinc-400">
            Loading your media library...
          </p>

        </div>

      ) : filtered.length === 0 ? (

        <div className={`${panel} py-16 text-center`}>

          <FolderOpen
            size={56}
            className="mx-auto mb-5 text-zinc-600"
          />

          <h2 className="text-xl font-semibold">
            {error
              ? 'Library unavailable'
              : 'No matching media'}
          </h2>

          <p className="mt-3 text-sm text-zinc-400">
            {error
              ? 'Refresh the library to try again.'
              : 'Create a podcast or change your search filters.'}
          </p>

          <Link
            to="/create"
            className="mt-5 inline-flex items-center
              gap-2 rounded-xl bg-violet-600 px-5 py-3"
          >
            <Plus size={18}/>
            Create Podcast
          </Link>

        </div>

      ) : (

        <>
          <p className="text-sm text-zinc-500">
            Showing {filtered.length} of {items.length} records
          </p>

          <div className={`grid gap-5 ${
            view === 'grid'
              ? 'sm:grid-cols-2 xl:grid-cols-3'
              : 'grid-cols-1'
          }`}>

            {filtered.map(item => (

              <article
                key={item.id}
                className={`${panel} flex flex-col gap-4
                  ${view === 'list'
                    ? 'md:flex-row md:items-center'
                    : ''}`}
              >

                {view === 'grid' && (
                  <div className="flex aspect-video
                    items-center justify-center rounded-xl
                    bg-gradient-to-br from-violet-950
                    to-zinc-950">

                    <AudioWaveform
                      size={65}
                      className="text-violet-400"
                    />

                  </div>
                )}

                <div className="min-w-0 flex-1">

                  <div className="mb-3 flex flex-wrap
                    items-center justify-between gap-2">

                    <span className="text-xs font-medium
                      text-violet-400">
                      PODCAST
                    </span>

                    <span className="text-xs text-zinc-500">
                      {formatDuration(
                        item.actual_duration_seconds
                      )}
                    </span>

                  </div>

                  <h2 className="break-words
                    text-lg font-semibold">
                    {item.title || 'Untitled Podcast'}
                  </h2>

                  <p className="mt-2 truncate
                    text-sm text-zinc-400">
                    {item.document_name}
                  </p>

                  <p className="mt-2 text-xs text-zinc-500">
                    {formatDate(item.created_at)}
                  </p>

                  {item.audio_available !== true && (
                    <p className="mt-3 text-xs text-amber-400">
                      Audio unavailable
                    </p>
                  )}

                </div>

                <div className="flex flex-wrap
                  items-center gap-2">

                  {item.audio_available === true && (
                    <>
                      <Link
                        to={`/audio/${item.id}`}
                        className="inline-flex items-center
                          gap-2 rounded-xl bg-violet-600
                          px-4 py-2 text-sm"
                      >
                        <Play size={16}/>
                        Listen
                      </Link>

                      <Link
                        to={`/video?podcast=${encodeURIComponent(item.id)}`}
                        className={button}
                      >
                        <Video size={17}/>
                        Video
                      </Link>

                      <a
                        href={getAudioUrl(
                          item.audio?.job_id || item.id
                        )}
                        download="podcast.mp3"
                        aria-label="Download audio"
                        className={button}
                      >
                        <Download size={17}/>
                      </a>
                    </>
                  )}

                  <button
                    type="button"
                    disabled={Boolean(deleting)}
                    onClick={() => handleDelete(item)}
                    aria-label={`Delete ${item.title}`}
                    className={`${button} text-red-400`}
                  >
                    {deleting === item.id
                      ? <LoaderCircle
                          size={17}
                          className="animate-spin"
                        />
                      : <Trash2 size={17}/>}
                  </button>

                </div>

              </article>

            ))}

          </div>
        </>
      )}

    </div>
  )
}
