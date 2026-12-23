import { useState, useEffect } from 'react'
import { Link, useSearchParams } from 'react-router-dom'

import {
  Video,
  Clapperboard,
  Headphones,
  Sparkles,
  FolderOpen,
  Download,
  Trash2,
  LoaderCircle,
  RefreshCw,
  ArrowLeft
} from 'lucide-react'

import {
  getPodcasts,
  generateAnimatedVideo,
  getVideoJob,
  getAnimatedVideoUrl,
  deletePodcast
} from '../services/api'

const panel =
  'rounded-2xl border border-zinc-800 bg-zinc-900/60 p-6'

const button =
  'inline-flex items-center justify-center gap-2 ' +
  'rounded-xl border border-zinc-700 px-4 py-3 ' +
  'text-sm hover:border-violet-500'

export default function VideoStudio() {
  const [params, setParams] = useSearchParams()

  const selected = params.get('podcast') || ''
  const jobId = params.get('job') || ''

  const [podcasts, setPodcasts] = useState([])
  const [loading, setLoading] = useState(true)
  const [submitting, setSubmitting] = useState(false)
  const [deleting, setDeleting] = useState(false)
  const [videoUrl, setVideoUrl] = useState('')
  const [videoReady, setVideoReady] = useState(false)
  const [videoDuration, setVideoDuration] = useState(null)
  const [error, setError] = useState('')
  const [connectionLost, setConnectionLost] = useState(false)

  const busy = submitting || Boolean(jobId) || deleting

  const podcast = podcasts.find(
    item => item.id === selected
  )

  async function loadPodcasts() {
    setLoading(true)
    setError('')

    try {
      const data = await getPodcasts()

      const items = Array.isArray(data)
        ? data
        : data.podcasts || []

      setPodcasts(
        items.filter(item =>
          item.status === 'COMPLETED' &&
          item.audio_available === true
        )
      )
    } catch {
      setError('Unable to load your podcast library.')
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    loadPodcasts()
  }, [])

  useEffect(() => {
    if (!jobId) return

    let active = true
    let timer

    async function poll() {
      try {
        const job = await getVideoJob(jobId)

        if (!active) return

        setConnectionLost(false)

        if (job.status === 'COMPLETED') {
          setVideoReady(false)
          setVideoDuration(null)

          setVideoUrl(
            getAnimatedVideoUrl(job.podcast_id)
            + '?t=' + Date.now()
          )

          setParams(
            { podcast: job.podcast_id },
            { replace: true }
          )

          return
        }

        if (job.status === 'FAILED') {
          setError(
            'Video generation failed. Please try again.'
          )

          setParams(
            { podcast: selected },
            { replace: true }
          )

          return
        }

        timer = setTimeout(poll, 3000)

      } catch (err) {
        if (!active) return

        if (err.response?.status === 404) {
          setError('Video generation job was not found.')

          setParams(
            { podcast: selected },
            { replace: true }
          )

          return
        }

        setConnectionLost(true)
        timer = setTimeout(poll, 5000)
      }
    }

    poll()

    return () => {
      active = false
      clearTimeout(timer)
    }
  }, [jobId, selected, setParams])

  function selectPodcast(id) {
    setParams(id ? { podcast: id } : {})
    setVideoUrl('')
    setVideoReady(false)
    setVideoDuration(null)
    setError('')
  }

  async function generate() {
    if (!podcast || busy) return

    setSubmitting(true)
    setError('')
    setVideoUrl('')
    setVideoReady(false)
    setVideoDuration(null)
    setConnectionLost(false)

    try {
      const result = await generateAnimatedVideo(selected)

      if (!result.job_id) {
        throw new Error('Missing video job ID.')
      }

      setParams({
        podcast: selected,
        job: result.job_id
      })

    } catch {
      setError(
        'Unable to start video generation. ' +
        'Check the backend and video worker.'
      )
    } finally {
      setSubmitting(false)
    }
  }

  function openSavedVideo() {
    if (!podcast || busy) return

    setError('')
    setVideoReady(false)
    setVideoDuration(null)

    setVideoUrl(
      getAnimatedVideoUrl(selected)
      + '?t=' + Date.now()
    )
  }

  async function handleDelete() {
    if (!podcast || busy) return

    if (!window.confirm(
      'Permanently delete this podcast, audio and associated video?'
    )) return

    setDeleting(true)
    setError('')

    try {
      await deletePodcast(selected)

      setPodcasts(current =>
        current.filter(item => item.id !== selected)
      )

      setParams({})
      setVideoUrl('')
      setVideoReady(false)
      setVideoDuration(null)

    } catch {
      setError('Unable to delete this podcast.')
    } finally {
      setDeleting(false)
    }
  }

  return (
    <div className="mx-auto max-w-5xl space-y-6">

      <Link
        to="/create"
        className="inline-flex items-center gap-2
          text-sm text-zinc-400 hover:text-white"
      >
        <ArrowLeft size={18}/>
        Back to Podcast Studio
      </Link>

      <div>
        <div className="mb-3 flex items-center gap-3">
          <Video size={36} className="text-violet-400"/>

          <h1 className="text-3xl font-bold">
            Video Studio
          </h1>
        </div>

        <p className="text-zinc-400">
          Bring your podcast conversations to life.
        </p>
      </div>

      <section className="rounded-3xl border
        border-violet-900 bg-gradient-to-br
        from-violet-950 to-zinc-950 p-8">

        <Clapperboard
          size={40}
          className="mb-5 text-violet-400"
        />

        <h2 className="text-3xl font-bold">
          From conversation to visualization.
        </h2>

        <p className="mt-4 max-w-xl text-zinc-300">
          Transform your approved audio podcasts
          into engaging studio videos.
        </p>
      </section>

      <section className={`${panel} mx-auto max-w-4xl
        space-y-6`}>

        <div className="flex items-center
          justify-between gap-3">

          <h2 className="text-xl font-semibold">
            Select Your Podcast
          </h2>

          <button
            type="button"
            disabled={busy || loading}
            onClick={loadPodcasts}
            aria-label="Refresh podcasts"
            className="rounded-lg border
              border-zinc-700 p-2"
          >
            <RefreshCw
              size={18}
              className={loading ? 'animate-spin' : ''}
            />
          </button>

        </div>

        <select
          aria-label="Select podcast"
          value={selected}
          disabled={busy || loading}
          onChange={e => selectPodcast(e.target.value)}
          className="w-full rounded-xl border
            border-zinc-700 bg-zinc-950 px-4 py-3
            outline-none focus:border-violet-500"
        >
          <option value="">
            {loading ? 'Loading podcasts...' : 'Select a podcast'}
          </option>

          {selected && !podcast && (
            <option value={selected}>
              Selected podcast
            </option>
          )}

          {podcasts.map(item => (
            <option key={item.id} value={item.id}>
              {item.title || item.document_name}
            </option>
          ))}
        </select>

        {!loading && podcasts.length === 0 && (
          <div className="rounded-xl bg-zinc-950 p-5">
            <p className="text-sm text-zinc-400">
              No approved audio podcasts available.
            </p>

            <Link
              to="/create"
              className="mt-3 inline-block
                text-sm text-violet-400"
            >
              Create an audio podcast first
            </Link>
          </div>
        )}

        {podcast && (
          <div className="flex items-center gap-4
            rounded-xl bg-violet-500/5 p-4">

            <Headphones
              size={28}
              className="shrink-0 text-violet-400"
            />

            <div className="min-w-0 flex-1">
              <p className="font-medium break-words">
                {podcast.title}
              </p>

              <p className="mt-1 truncate
                text-xs text-zinc-500">
                {podcast.document_name}
              </p>
            </div>

            <Link
              to={`/audio/${podcast.id}`}
              className="text-sm text-violet-400"
            >
              Listen
            </Link>
          </div>
        )}

        <div className="flex flex-wrap
          justify-center gap-3">

          <button
            type="button"
            disabled={!podcast || busy || loading}
            onClick={generate}
            className="inline-flex items-center
              justify-center gap-2 rounded-xl
              bg-violet-600 px-5 py-3
              font-medium hover:bg-violet-500"
          >
            <Sparkles size={20}/>
            Generate Video
          </button>

          <button
            type="button"
            disabled={!podcast || busy || loading}
            onClick={openSavedVideo}
            className={button}
          >
            <FolderOpen size={20}/>
            Open Saved Video
          </button>

        </div>

        {error && (
          <div role="alert" className="rounded-xl
            border border-red-900 bg-red-500/5
            p-4 text-sm text-red-400">
            {error}
          </div>
        )}

        {(submitting || jobId) ? (

          <div className="flex min-h-64 flex-col
            items-center justify-center rounded-2xl
            border border-violet-900 bg-violet-500/5
            p-8 text-center">

            <LoaderCircle
              size={48}
              className="mb-6 animate-spin text-violet-400"
            />

            <h3 className="text-xl font-semibold">
              Generating your podcast video...
            </h3>

            <p className="mt-3 text-sm text-zinc-400">
              Please wait while your video is being generated.
            </p>

            {connectionLost && (
              <p className="mt-4 text-sm text-amber-400">
                Connection interrupted. Reconnecting...
              </p>
            )}

          </div>

        ) : videoUrl ? (

          <div className="space-y-4">

            <video
              key={videoUrl}
              src={videoUrl}
              controls
              autoPlay
              playsInline
              preload="metadata"
              className="aspect-video w-full
                rounded-2xl bg-black"
              onLoadedMetadata={event => {
                const duration = event.currentTarget.duration
                setVideoDuration(
                  Number.isFinite(duration) ? duration : null
                )
              }}
              onLoadedData={() => setVideoReady(true)}
              onError={() => {
                setVideoReady(false)
                setVideoUrl('')
                setError(
                  'Saved video unavailable or playback failed.'
                )
              }}
            />

            <p className="text-center text-sm text-zinc-400">
              Podcast video
              {videoDuration !== null && (
                <> · {Math.floor(videoDuration / 60)}:{String(
                  Math.floor(videoDuration % 60)
                ).padStart(2, '0')}</>
              )}
            </p>

          </div>

        ) : (

          <div className="flex aspect-video flex-col
            items-center justify-center rounded-2xl
            border border-zinc-800 bg-zinc-950
            p-5 text-center">

            <Clapperboard
              size={56}
              className="mb-5 text-zinc-600"
            />

            <h3 className="font-semibold">
              Your video will appear here
            </h3>

            <p className="mt-2 text-sm text-zinc-500">
              Generate or open a saved video.
            </p>

          </div>

        )}

        <div className="flex flex-wrap
          justify-center gap-3">

          {videoReady && videoUrl && (
            <a
              href={videoUrl}
              download="podcast-video.mp4"
              className={button}
            >
              <Download size={18}/>
              Download MP4
            </a>
          )}

          <button
            type="button"
            disabled={!podcast || busy}
            onClick={handleDelete}
            className={`${button} text-red-400`}
          >
            <Trash2 size={18}/>
            {deleting ? 'Deleting...' : 'Delete Podcast'}
          </button>

        </div>

      </section>

      <p className="text-center text-xs text-zinc-500">
        PodcastCraft AI · Intelligent Video Studio
      </p>

    </div>
  )
}
