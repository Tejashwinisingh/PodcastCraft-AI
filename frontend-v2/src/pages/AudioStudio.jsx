import { useState, useEffect, useRef } from 'react'
import {
  Link,
  useParams,
  useNavigate,
  useSearchParams
} from 'react-router-dom'

import {
  Headphones,
  AudioWaveform,
  Play,
  Pause,
  RotateCcw,
  RotateCw,
  Volume2,
  VolumeX,
  Download,
  Video,
  Search,
  Trash2,
  LoaderCircle,
  ArrowLeft,
  FileText
} from 'lucide-react'

import {
  getPodcast,
  getPodcasts,
  getAudioUrl,
  deletePodcast
} from '../services/api'

const panel =
  'rounded-2xl border border-zinc-800 bg-zinc-900/60 p-6'

const button =
  'inline-flex items-center justify-center gap-2 ' +
  'rounded-xl border border-zinc-700 px-4 py-3 ' +
  'text-sm hover:border-violet-500'

function formatTime(seconds) {
  if (!Number.isFinite(seconds)) return '0:00'

  const minutes = Math.floor(seconds / 60)
  const remaining = Math.floor(seconds % 60)

  return `${minutes}:${String(remaining).padStart(2, '0')}`
}

function AudioLibrary() {
  const [items, setItems] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  useEffect(() => {
    let active = true

    getPodcasts()
      .then(data => {
        if (active) {
          setItems(
            (data.podcasts || []).filter(
              item => item.audio_available === true
            )
          )
        }
      })
      .catch(() => {
        if (active) setError('Unable to load audio podcasts.')
      })
      .finally(() => {
        if (active) setLoading(false)
      })

    return () => { active = false }
  }, [])

  return (
    <div className="space-y-6">
      <h1 className="text-3xl font-bold">Audio Studio</h1>

      <p className="text-zinc-400">
        Select a podcast to start listening.
      </p>

      {loading && (
        <LoaderCircle className="animate-spin text-violet-400"/>
      )}

      {error && <p role="alert" className="text-red-400">{error}</p>}

      {!loading && !error && items.length === 0 && (
        <div className={panel}>
          <p className="mb-4">No available audio podcasts.</p>
          <Link to="/create" className={button}>
            Create Podcast
          </Link>
        </div>
      )}

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
        {items.map(item => (
          <Link
            key={item.id}
            to={`/audio/${item.id}`}
            className={`${panel} hover:border-violet-500`}
          >
            <Headphones
              size={32}
              className="mb-4 text-violet-400"
            />

            <h2 className="font-semibold">
              {item.title || 'Untitled Podcast'}
            </h2>

            <p className="mt-2 break-all text-sm text-zinc-400">
              {item.document_name}
            </p>

            <p className="mt-4 text-sm text-violet-400">
              Listen Now
            </p>
          </Link>
        ))}
      </div>
    </div>
  )
}

function AudioPlayer({ podcast, autoPlay = false, onAutoplayAttempted }) {
  const audioRef = useRef(null)
  const autoplayAttempted = useRef(false)

  const [playing, setPlaying] = useState(false)
  const [currentTime, setCurrentTime] = useState(0)
  const [duration, setDuration] = useState(0)
  const [volume, setVolume] = useState(1)
  const [muted, setMuted] = useState(false)
  const [speed, setSpeed] = useState(1)
  const [error, setError] = useState('')
  const [autoplayBlocked, setAutoplayBlocked] = useState(false)

  const audioId = podcast.audio?.job_id || podcast.id
  const audioUrl = getAudioUrl(audioId)

  useEffect(() => {
    autoplayAttempted.current = false
  }, [audioUrl])

  function attemptAutoplay() {
    if (!autoPlay || autoplayAttempted.current) return

    const audio = audioRef.current

    if (!audio || !audio.paused) {
      autoplayAttempted.current = true
      onAutoplayAttempted?.()
      return
    }

    autoplayAttempted.current = true
    audio.play()
      .then(() => setError(''))
      .catch(err => {
        if (err.name === 'NotAllowedError') {
          setAutoplayBlocked(true)
        } else if (err.name !== 'AbortError') {
          setError('Unable to start playback. Use Play Podcast to try again.')
        }
      })
      .finally(() => onAutoplayAttempted?.())
  }

  async function togglePlayback() {
    const audio = audioRef.current

    if (!audio) return

    if (!audio.paused) {
      audio.pause()
      return
    }

    try {
      await audio.play()
      setAutoplayBlocked(false)
      setError('')
    } catch {
      setError('Unable to play this audio. Please try again.')
    }
  }

  function seek(value) {
    const audio = audioRef.current

    if (!audio || !Number.isFinite(audio.duration)) return

    audio.currentTime = Math.max(
      0,
      Math.min(Number(value), audio.duration)
    )

    setCurrentTime(audio.currentTime)
  }

  function changeVolume(value) {
    const audio = audioRef.current

    if (!audio) return

    const nextVolume = Number(value)

    audio.volume = nextVolume
    audio.muted = false

    setVolume(nextVolume)
    setMuted(false)
  }

  function toggleMute() {
    const audio = audioRef.current

    if (!audio) return

    audio.muted = !audio.muted
    setMuted(audio.muted)
  }

  function changeSpeed(value) {
    const audio = audioRef.current

    if (!audio) return

    audio.playbackRate = Number(value)
    setSpeed(Number(value))
  }

  return (
    <section className="rounded-3xl border border-violet-900
      bg-gradient-to-br from-violet-950 to-zinc-950
      p-6 md:p-10">

      <audio
        ref={audioRef}
        src={audioUrl}
        preload="metadata"
        onPlay={() => {
          setPlaying(true)
          setAutoplayBlocked(false)
        }}
        onPause={() => setPlaying(false)}
        onEnded={() => setPlaying(false)}
        onTimeUpdate={e => setCurrentTime(e.target.currentTime)}
        onLoadedMetadata={e => {
          const length = e.target.duration
          setDuration(Number.isFinite(length) ? length : 0)
        }}
        onCanPlay={attemptAutoplay}
        onError={() => {
          setPlaying(false)
          setError('Audio is unavailable or could not be loaded.')
        }}
      />

      <div className="mb-8 text-center">

        <AudioWaveform
          size={100}
          className={`mx-auto mb-6 text-violet-400 ${
            playing ? 'animate-pulse' : ''
          }`}
        />

        <h2 className="text-2xl font-bold md:text-3xl">
          {podcast.title || 'Untitled Podcast'}
        </h2>

        <p className="mt-3 text-sm text-zinc-400">
          Alex and Sarah · English
        </p>

      </div>

      {autoplayBlocked && (
        <button
          type="button"
          onClick={togglePlayback}
          className="mb-6 flex w-full items-center justify-center
            gap-3 rounded-xl bg-violet-600 px-5 py-4
            text-lg font-semibold hover:bg-violet-500"
        >
          <Play size={24}/>
          Play Podcast
        </button>
      )}

      <input
        type="range"
        aria-label="Playback position"
        min="0"
        max={duration || 1}
        step="0.1"
        value={currentTime}
        disabled={!duration}
        onChange={e => seek(e.target.value)}
        className="w-full accent-violet-500"
      />

      <div className="mt-2 flex justify-between
        text-xs text-zinc-400">

        <span>{formatTime(currentTime)}</span>
        <span>{formatTime(duration)}</span>

      </div>

      <div className="my-8 flex items-center
        justify-center gap-8">

        <button
          type="button"
          aria-label="Rewind 15 seconds"
          onClick={() => seek(currentTime - 15)}
          className="text-zinc-300 hover:text-white"
        >
          <RotateCcw size={26}/>
          <span className="text-xs">15s</span>
        </button>

        <button
          type="button"
          aria-label={playing ? 'Pause' : 'Play'}
          onClick={togglePlayback}
          className="flex h-16 w-16 items-center
            justify-center rounded-full bg-violet-600
            hover:bg-violet-500"
        >
          {playing ? <Pause size={30}/> : <Play size={30}/>}
        </button>

        <button
          type="button"
          aria-label="Forward 15 seconds"
          onClick={() => seek(currentTime + 15)}
          className="text-zinc-300 hover:text-white"
        >
          <RotateCw size={26}/>
          <span className="text-xs">15s</span>
        </button>

      </div>

      <div className="flex flex-wrap items-center
        justify-between gap-5">

        <div className="flex items-center gap-3">

          <button
            type="button"
            aria-label={muted ? 'Unmute' : 'Mute'}
            onClick={toggleMute}
          >
            {muted ? <VolumeX size={20}/> : <Volume2 size={20}/>}
          </button>

          <input
            type="range"
            aria-label="Volume"
            min="0"
            max="1"
            step="0.01"
            value={muted ? 0 : volume}
            onChange={e => changeVolume(e.target.value)}
            className="w-24 accent-violet-500"
          />

        </div>

        <select
          aria-label="Playback speed"
          value={speed}
          onChange={e => changeSpeed(e.target.value)}
          className="rounded-lg border border-zinc-700
            bg-zinc-950 px-3 py-2 text-sm"
        >
          {[0.75, 1, 1.25, 1.5, 2].map(value => (
            <option key={value} value={value}>
              {value}x
            </option>
          ))}
        </select>

      </div>

      {autoplayBlocked && (
        <p className="mt-5 text-center text-sm text-zinc-400">
          Press Play to start listening.
        </p>
      )}

      {error && (
        <p role="alert" className="mt-5 text-sm text-red-400">
          {error}
        </p>
      )}

    </section>
  )
}

export default function AudioStudio() {
  const { id } = useParams()
  const navigate = useNavigate()
  const [searchParams, setSearchParams] = useSearchParams()
  const autoplayRequested = searchParams.get('autoplay') === '1'

  const [podcast, setPodcast] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [search, setSearch] = useState('')
  const [deleting, setDeleting] = useState(false)

  useEffect(() => {
    if (!id) return

    let active = true

    setLoading(true)
    setPodcast(null)
    setError('')
    setSearch('')

    getPodcast(id)
      .then(data => {
        if (active) setPodcast(data)
      })
      .catch(() => {
        if (active) setError('Unable to load podcast.')
      })
      .finally(() => {
        if (active) setLoading(false)
      })

    return () => { active = false }
  }, [id])

  async function handleDelete() {
    if (!podcast || deleting) return

    if (!window.confirm(
      'Delete this podcast and its associated media permanently?'
    )) return

    setDeleting(true)
    setError('')

    try {
      await deletePodcast(podcast.id)
      navigate('/library', { replace: true })
    } catch {
      setError('Unable to delete podcast.')
    } finally {
      setDeleting(false)
    }
  }

  function clearAutoplayRequest() {
    if (!autoplayRequested) return

    setSearchParams(current => {
      const next = new URLSearchParams(current)
      next.delete('autoplay')
      return next
    }, { replace: true })
  }

  if (!id) return <AudioLibrary/>

  const dialogue = Array.isArray(podcast?.script?.dialogue)
    ? podcast.script.dialogue
    : []

  const filtered = dialogue.filter(line =>
    `${line.speaker} ${line.text}`
      .toLowerCase()
      .includes(search.toLowerCase())
  )

  return (
    <div className="mx-auto max-w-5xl space-y-6">

      <Link
        to="/library"
        className="inline-flex items-center gap-2
          text-sm text-zinc-400 hover:text-white"
      >
        <ArrowLeft size={18}/>
        Back to Media Library
      </Link>

      <div>
        <h1 className="text-3xl font-bold">Audio Studio</h1>

        <p className="mt-2 text-zinc-400">
          Listen, explore and manage your podcasts.
        </p>
      </div>

      {loading && (
        <LoaderCircle className="animate-spin text-violet-400"/>
      )}

      {error && (
        <p role="alert" className="rounded-xl
          border border-red-900 p-4 text-red-400">
          {error}
        </p>
      )}

      {podcast && (
        <>
          {podcast.audio_available === true ? (
            <>
              <AudioPlayer
                key={podcast.id}
                podcast={podcast}
                autoPlay={autoplayRequested}
                onAutoplayAttempted={clearAutoplayRequest}
              />

              <div className="flex flex-wrap gap-3">

                <a
                  href={getAudioUrl(
                    podcast.audio?.job_id || podcast.id
                  )}
                  download="podcast.mp3"
                  className={button}
                >
                  <Download size={18}/>
                  Download MP3
                </a>

                <Link
                  to={`/video?podcast=${encodeURIComponent(podcast.id)}`}
                  className="inline-flex items-center gap-2
                    rounded-xl bg-violet-600 px-4 py-3
                    text-sm hover:bg-violet-500"
                >
                  <Video size={18}/>
                  Create Video
                </Link>

                <button
                  type="button"
                  disabled={deleting}
                  onClick={handleDelete}
                  className={`${button} text-red-400`}
                >
                  <Trash2 size={18}/>
                  {deleting ? 'Deleting...' : 'Delete Podcast'}
                </button>

              </div>
            </>
          ) : (
            <div className={panel}>
              <p className="text-amber-400">
                Audio is unavailable or requires review.
              </p>
            </div>
          )}

          <section className={panel}>

            <h2 className="mb-5 flex items-center
              gap-3 text-xl font-semibold">

              <FileText className="text-violet-400"/>
              Podcast Transcript
            </h2>

            <div className="mb-6 flex items-center gap-3
              rounded-xl border border-zinc-700
              bg-zinc-950 px-4 py-3">

              <Search size={20} className="text-zinc-500"/>

              <input
                aria-label="Search transcript"
                value={search}
                onChange={e => setSearch(e.target.value)}
                placeholder="Search transcript..."
                className="w-full bg-transparent outline-none"
              />

            </div>

            {filtered.length === 0 && (
              <p className="text-sm text-zinc-500">
                {search
                  ? 'No matching transcript entries.'
                  : 'Transcript unavailable.'}
              </p>
            )}

            <div className="space-y-6">

              {filtered.map((line, index) => (

                <div
                  key={index}
                  className="flex items-start gap-4"
                >

                  <div className={`flex h-10 w-10
                    shrink-0 items-center justify-center
                    rounded-full font-semibold ${
                      line.speaker === 'Alex'
                        ? 'bg-violet-500/15 text-violet-400'
                        : 'bg-emerald-500/15 text-emerald-400'
                    }`}>

                    {line.speaker?.charAt(0)}

                  </div>

                  <div className="min-w-0 flex-1">

                    <p className={`mb-2 font-semibold ${
                      line.speaker === 'Alex'
                        ? 'text-violet-400'
                        : 'text-emerald-400'
                    }`}>

                      {line.speaker}

                    </p>

                    <p className="break-words leading-relaxed
                      text-zinc-300">

                      {line.text}

                    </p>

                  </div>

                </div>
              ))}

            </div>

          </section>
        </>
      )}

    </div>
  )
}
