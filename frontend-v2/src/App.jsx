import NewSettings from './pages/Settings'
import ActivityPage from './pages/Activity'
import NewMediaLibrary from './pages/MediaLibrary'
import NewVideoStudio from './pages/VideoStudio'
import WorkspaceDashboard from './pages/Dashboard'
import PodcastStudio from './pages/PodcastStudio'
import EnterpriseStudio from './pages/EnterpriseStudio'
import SmartClassroom from './pages/SmartClassroom'
import AudioStudioPage from './pages/AudioStudio'
import { useState, useEffect, useRef } from 'react'
import {
  BrowserRouter, Routes, Route,
  Link, useNavigate, useParams
} from 'react-router-dom'
import {
  AudioWaveform, UploadCloud, Headphones,
  Clock, Plus, FileText, Sparkles,
  Download, LoaderCircle, Video, Trash2
} from 'lucide-react'

import MainLayout from './layouts/MainLayout'
import {
  getHealth, getJobs, getJob,
  getPodcasts,
  createPodcast, generateVideo, getVideoUrl, deletePodcast,
  generateAnimatedVideo, getVideoJob, getAnimatedVideoUrl
} from './services/api'

const panel = 'rounded-2xl border border-zinc-800 bg-[#111113] p-6'
const button = 'inline-flex items-center justify-center gap-2 rounded-xl bg-violet-600 px-5 py-3 font-medium text-white hover:bg-violet-500 disabled:opacity-50'
const field = 'w-full rounded-xl border border-zinc-800 bg-zinc-950 p-4 outline-none focus:border-violet-500'

function Heading({title, description}) {
  return (
    <div className="mb-8">
      <h1 className="text-3xl font-semibold">{title}</h1>
      <p className="mt-2 text-zinc-400">{description}</p>
    </div>
  )
}

function ErrorMessage({message}) {
  return message ? (
    <div className="my-4 rounded-xl border border-red-900 bg-red-950/30 p-4 text-red-300">
      {message}
    </div>
  ) : null
}


function DeletePodcastButton({podcast, onDeleted, disabled = false}) {
  const [deleting, setDeleting] = useState(false)
  const [error, setError] = useState('')

  async function handleDelete() {
    if (deleting || disabled) return

    const confirmed = window.confirm(
      `Delete "${podcast.title || 'Podcast'}"? This removes its saved audio and video and cannot be undone.`
    )

    if (!confirmed) return

    setDeleting(true)
    setError('')

    try {
      await deletePodcast(podcast.id)
      onDeleted(podcast.id)
    } catch {
      setError('Unable to delete podcast. Please try again.')
    } finally {
      setDeleting(false)
    }
  }

  return (
    <div>
      <button
        type="button"
        disabled={deleting || disabled}
        onClick={handleDelete}
        className="inline-flex items-center justify-center gap-2 rounded-xl border border-red-900 bg-red-950/30 px-5 py-3 text-red-400 hover:bg-red-900/40 disabled:opacity-50"
      >
        {deleting
          ? <LoaderCircle size={18} className="animate-spin"/>
          : <Trash2 size={18}/>}
        {deleting ? 'Deleting...' : 'Delete Podcast'}
      </button>
      <ErrorMessage message={error}/>
    </div>
  )
}

function PodcastCard({podcast}) {
  return (
    <Link to={`/audio/${podcast.id}`} className={panel + ' block hover:border-violet-500'}>
      <div className="mb-5 flex h-28 items-center justify-center rounded-xl bg-violet-500/10">
        <AudioWaveform size={48} className="text-violet-400"/>
      </div>
      <h3 className="font-semibold">{podcast.title || 'Podcast'}</h3>
      <p className="mt-2 text-sm text-zinc-400">
        {podcast.document_name}
      </p>
      <p className="mt-3 text-xs text-zinc-500">{podcast.status}</p>
    </Link>
  )
}

function Dashboard() {
  const [data, setData] = useState(null)
  const [error, setError] = useState('')

  useEffect(() => {
    Promise.all([getHealth(), getPodcasts(), getJobs(5)])
      .then(([health, podcasts, jobs]) =>
        setData({health, podcasts, jobs}))
      .catch(() => setError('Unable to connect to backend.'))
  }, [])

  return (
    <>
      <Heading title="Dashboard" description="Your AI-powered podcast workspace."/>
      <div className="relative mb-8 overflow-hidden rounded-3xl border border-violet-900 bg-gradient-to-br from-violet-950 to-zinc-950 p-10">
        <Sparkles className="mb-5 text-violet-400" size={32}/>
        <h2 className="max-w-xl text-4xl font-bold leading-tight">
          Turn documents into conversations.
        </h2>
        <p className="my-5 max-w-lg text-zinc-300">
          Transform your knowledge into engaging two-host podcasts using intelligent AI agents.
        </p>
        <Link to="/create" className={button}>
          <Plus size={20}/> Create Podcast
        </Link>
      </div>

      <ErrorMessage message={error}/>

      <div className="mb-8 grid grid-cols-3 gap-4">
        {[
          ['Podcasts', data?.podcasts?.total, Headphones],
          ['Processing', data?.health?.processing_jobs, AudioWaveform],
          ['Queued', data?.health?.queued_jobs, Clock]
        ].map(([label, value, Icon]) => (
          <div key={label} className={panel}>
            <Icon className="mb-4 text-violet-400"/>
            <p className="text-zinc-400">{label}</p>
            <p className="mt-2 text-3xl font-semibold">{value ?? '—'}</p>
          </div>
        ))}
      </div>

      <h2 className="mb-4 text-xl font-semibold">Recent podcasts</h2>
      <div className="grid grid-cols-3 gap-4">
        {data?.podcasts?.podcasts?.slice(0,3).map(p =>
          <PodcastCard key={p.id} podcast={p}/>
        )}
      </div>
      {data && !data.podcasts.podcasts.length &&
        <div className={panel}>No podcasts yet. Create your first podcast.</div>}

      <h2 className="mb-4 mt-8 text-xl font-semibold">Recent jobs</h2>
      <div className={panel}>
        {data?.jobs?.jobs?.map(job => (
          <Link key={job.id} to={`/processing/${job.id}`}
            className="flex justify-between border-b border-zinc-800 py-4 last:border-0">
            <span>{job.document_name || 'Podcast job'}</span>
            <span className="text-violet-400">{job.status}</span>
          </Link>
        ))}
      </div>
    </>
  )
}

function Create() {
  const [file, setFile] = useState(null)
  const [prompt, setPrompt] = useState('Explain this document in simple English.')
  const [duration, setDuration] = useState(5)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const navigate = useNavigate()

  async function submit(e) {
    e.preventDefault()
    if (!file) return setError('Select a document.')
    if (!Number.isInteger(Number(duration)) ||
        Number(duration) < 1 || Number(duration) > 30)
      return setError('Enter a duration between 1 and 30 minutes.')
    if (file.size > 10 * 1024 * 1024)
      return setError('Maximum file size is 10 MB.')
    setBusy(true)
    setError('')
    try {
      const result = await createPodcast(file, prompt, duration)
      if (!result.job_id) throw new Error('Job ID missing.')
      navigate(`/processing/${result.job_id}`)
    } catch {
      setError('Unable to submit the podcast. Check recent jobs before retrying.')
    } finally {
      setBusy(false)
    }
  }

  return (
    <>
      <Heading title="Create Podcast" description="Upload a document and customize your conversation."/>
      <form onSubmit={submit} className="max-w-3xl mx-auto w-full space-y-6">
        <div className={panel}>
          <h2 className="mb-4 font-semibold">Source document</h2>
          <label className="flex cursor-pointer flex-col items-center rounded-2xl border-2 border-dashed border-zinc-700 p-10 hover:border-violet-500">
            <UploadCloud size={40} className="mb-4 text-violet-400"/>
            <span>{file ? file.name : 'Click to upload document'}</span>
            <span className="mt-2 text-sm text-zinc-500">PDF, DOCX, TXT, PPTX · Maximum 10 MB</span>
            <input type="file" accept=".pdf,.docx,.txt,.pptx"
              className="hidden"
              onChange={e => setFile(e.target.files[0] || null)}/>
          </label>
        </div>

        <div className={panel}>
          <label className="mb-3 block font-semibold">Podcast instructions</label>
          <textarea required maxLength={2000} rows={5}
            className={field} value={prompt}
            onChange={e => setPrompt(e.target.value)}/>
          <label className="mb-3 mt-6 block font-semibold">
            Podcast duration
          </label>
          <div className="flex items-center gap-4">
            <input
              type="number"
              min="1"
              max="30"
              step="1"
              required
              placeholder="Enter duration"
              value={duration}
              className={field}
              onChange={e => setDuration(e.target.value)}
            />
            <span className="text-zinc-400">Minutes</span>
          </div>
          <p className="mt-2 text-sm text-zinc-500">
            Enter your desired duration (1–30 minutes).
          </p>
          <p className="mt-5 text-sm text-zinc-400">Hosts: Alex and Sarah · English</p>
        </div>

        <ErrorMessage message={error}/>
        <button disabled={busy} className={button}>
          {busy ? <LoaderCircle className="animate-spin"/> : <Sparkles/>}
          {busy ? 'Submitting...' : 'Generate Podcast'}
        </button>
      </form>
    </>
  )
}

const STAGE_LABELS = {
  QUEUED: 'Waiting to start',
  PIPELINE_EXECUTION: 'Starting generation',
  DOCUMENT_EXTRACTION: 'Reading document',
  CHUNKING: 'Researching content',
  VECTOR_STORAGE: 'Researching content',
  RESEARCH: 'Researching content',
  SCRIPT_GENERATION: 'Writing podcast script',
  DURATION_OPTIMIZATION: 'Writing podcast script',
  FACT_CHECKING: 'Verifying facts',
  SCRIPT_CORRECTION: 'Correcting script',
  DURATION_VALIDATION: 'Preparing audio',
  VOICE_GENERATION: 'Generating voices',
  AUDIO_DURATION_VALIDATION: 'Preparing audio',
  COMPLETED: 'Podcast ready',
  REVIEW_REQUIRED: 'Review required to continue',
  FAILED: 'Generation failed',
}

const STATUS_LABELS = {
  QUEUED: 'Queued',
  PROCESSING: 'In progress',
  COMPLETED: 'Podcast ready',
  REVIEW_REQUIRED: 'Review required',
  FAILED: 'Generation failed',
  CANCELLED: 'Cancelled',
}

function Processing() {
  const {id} = useParams()
  const navigate = useNavigate()
  const redirectedJobId = useRef(null)
  const [job, setJob] = useState(null)
  const [error, setError] = useState('')

  useEffect(() => {
    let active = true
    let timer
    async function poll() {
      try {
        const result = await getJob(id)
        if (!active) return
        setJob(result)
        setError('')
        if (!['COMPLETED','FAILED','REVIEW_REQUIRED','CANCELLED'].includes(result.status))
          timer = setTimeout(poll, 3000)
      } catch {
        if (!active) return
        setError('Connection interrupted. Retrying...')
        timer = setTimeout(poll, 5000)
      }
    }
    poll()
    return () => {
      active = false
      clearTimeout(timer)
    }
  }, [id])

  useEffect(() => {
    if (job?.status !== 'COMPLETED') return

    if (redirectedJobId.current === id) return

    const podcastId = job.result?.audio?.job_id ||
      job.result?.document_id

    if (podcastId) {
      redirectedJobId.current = id
      navigate(`/audio/${podcastId}?autoplay=1`, { replace: true })
    } else {
      redirectedJobId.current = id
      navigate('/library', { replace: true })
    }
  }, [id, job?.status, job?.result, navigate])

  const completed = job?.status === 'COMPLETED'
  const running = !job || ['QUEUED','PROCESSING'].includes(job.status)
  const statusLabel = STATUS_LABELS[job?.status] || 'Loading podcast'
  const stageLabel = STAGE_LABELS[job?.current_stage] ||
    (job?.status === 'REVIEW_REQUIRED'
      ? 'Review required to continue'
      : job?.status === 'COMPLETED'
        ? 'Podcast ready'
        : 'Waiting for backend progress')

  return (
    <>
      <Heading title="Podcast Generation" description="Follow your podcast generation status."/>
      <div className={panel + ' max-w-3xl mx-auto w-full text-center'}>
        <AudioWaveform size={64} className={'mx-auto my-8 text-violet-400 ' + (running ? 'animate-pulse' : '')}/>
        <h2 className="text-2xl font-semibold">{statusLabel}</h2>
        <p className="my-4 text-zinc-300" aria-live="polite">
          {stageLabel}
        </p>
        {running && <LoaderCircle className="mx-auto animate-spin text-violet-400"/>}
        {completed && <Link to="/library" className={button}>Open Podcast Library</Link>}
        {job?.status === 'REVIEW_REQUIRED' && (
          job.result?.privacy_review_required ? (
            <p className="text-amber-400">
              Privacy quarantine blocks audio generation for this job.
            </p>
          ) : job.result?.suggested_script ? (
            <Link
              to={`/activity?review=${encodeURIComponent(id)}`}
              className={button}
            >
              Review and Continue
            </Link>
          ) : (
            <p className="text-amber-400">
              This job needs review, but no reviewable script is available.
              Check Activity for details.
            </p>
          )
        )}
        {job?.status === 'FAILED' &&
          <p className="text-red-400">Generation failed. Check backend logs.</p>}
        <ErrorMessage message={error}/>
        <p className="mt-8 break-all text-xs text-zinc-500">Job ID: {id}</p>
      </div>
    </>
  )
}

function VideoStudio() {
  const [podcasts, setPodcasts] = useState([])
  const [selected, setSelected] = useState('')
  const [loading, setLoading] = useState(false)
  const [videoUrl, setVideoUrl] = useState('')
  const [error, setError] = useState('')
  const [jobId, setJobId] = useState('')
  const [stage, setStage] = useState('')
  const [animated, setAnimated] = useState(false)

  useEffect(() => {
    getPodcasts()
      .then(data => {
        const items = Array.isArray(data)
          ? data
          : data.podcasts || data.items || []

        setPodcasts(items.filter(p =>
          p.status === 'COMPLETED' && p.audio_available
        ))
      })
      .catch(() => setError('Unable to load podcasts.'))
  }, [])

  useEffect(() => {
    if (!jobId) return

    let cancelled = false
    let timer

    async function poll() {
      try {
        const job = await getVideoJob(jobId)

        if (cancelled) return

        setStage(job.current_stage || job.status)

        if (job.status === 'COMPLETED') {
          setVideoUrl(
            getAnimatedVideoUrl(job.podcast_id)
            + '?t=' + Date.now()
          )
          setLoading(false)
          setJobId('')
          return
        }

        if (job.status === 'FAILED') {
          setError(job.error || 'Animation failed.')
          setLoading(false)
          setJobId('')
          return
        }

        timer = setTimeout(poll, 3000)

      } catch {
        if (!cancelled) {
          setStage('Connection interrupted. Retrying...')
          timer = setTimeout(poll, 5000)
        }
      }
    }

    poll()

    return () => {
      cancelled = true
      clearTimeout(timer)
    }
  }, [jobId])

  async function handleAnimatedGenerate() {
    if (!selected || loading) return

    setLoading(true)
    setAnimated(true)
    setError('')
    setVideoUrl('')
    setStage('Submitting animation job...')

    try {
      const job = await generateAnimatedVideo(selected)
      setJobId(job.job_id)
      setStage(job.status)
    } catch (err) {
      setError(
        err.response?.data?.detail ||
        'Unable to start animation.'
      )
      setLoading(false)
    }
  }

  async function handleGenerate() {
    if (!selected || loading) return

    setLoading(true)
    setAnimated(false)
    setError('')
    setVideoUrl('')

    try {
      await generateVideo(selected)
      setVideoUrl(getVideoUrl(selected) + '?t=' + Date.now())
    } catch {
      setError('Video generation failed. Please try again.')
    } finally {
      setLoading(false)
    }
  }

  return (
    <>
      <Heading
        title="Video Studio"
        description="Transform your audio podcasts into studio videos."
      />

      <div className={panel + ' mx-auto max-w-4xl space-y-6'}>

        <div className="text-center">
          <Video size={48}
            className="mx-auto mb-4 text-violet-400"/>
          <h2 className="text-xl font-semibold">
            Create Podcast Video
          </h2>
          <p className="mt-2 text-zinc-400">
            Select an approved audio podcast from your library.
          </p>
        </div>

        <select
          className={field}
          value={selected}
          disabled={loading}
          onChange={e => {
            setSelected(e.target.value)
            setVideoUrl('')
            setError('')
          }}
        >
          <option value="">Select a podcast</option>
          {podcasts.map(p => (
            <option key={p.id} value={p.id}>
              {p.title || p.document_name}
            </option>
          ))}
        </select>

        <div className="flex flex-wrap justify-center gap-3">

          <button
            className={button}
            disabled={!selected || loading}
            onClick={handleAnimatedGenerate}
          >
            <Sparkles size={20}/>
            Generate Video
          </button>

          <button
            className={button}
            disabled={!selected || loading}
            onClick={() => {
              setError('')
              setAnimated(true)
              setVideoUrl(
                getAnimatedVideoUrl(selected)
                + '?t=' + Date.now()
              )
            }}
          >
            <Video size={20}/>
            Open Saved Video
          </button>
          

          
          {selected && podcasts.find(p => p.id === selected) && (
            <DeletePodcastButton
              podcast={podcasts.find(p => p.id === selected)}
              disabled={loading}
              onDeleted={id => {
                setPodcasts(current =>
                  current.filter(p => p.id !== id)
                )
                setSelected('')
                setVideoUrl('')
                setError('')
              }}
            />
          )}

        </div>

        <ErrorMessage message={error}/>

        {loading && (
          <div className="rounded-xl bg-violet-500/10 p-8 text-center">
            <LoaderCircle size={36}
              className="mx-auto mb-4 animate-spin text-violet-400"/>
            <p>{animated
              ? 'Generating your podcast video...'
              : 'Generating static podcast video...'}
            </p>
            
            <p className="mt-2 text-sm text-zinc-400">
              {animated
                ? 'Please wait while your video is being generated.'
                : 'Processing audio and rendering studio video.'}
            </p>
          </div>
        )}

        {videoUrl && (
          <div className="space-y-4">
            <p className="text-center text-sm text-violet-400">
              {animated
                ? 'Podcast video (8-second clip)'
                : 'Full-length static podcast video'}
            </p>
            <video
              key={videoUrl}
              src={videoUrl}
              controls
              autoPlay
              playsInline
              className="aspect-video w-full rounded-xl bg-black"
              onError={() =>
                setError('Saved video unavailable or playback failed.')
              }
            />

            <div className="flex justify-center">
              <a href={videoUrl}
                download={animated ? 'podcast-video.mp4' : 'podcast.mp4'}
                className={button}>
                <Download size={18}/> Download MP4
              </a>
            </div>
          </div>
        )}

        <p className="text-center text-xs text-zinc-500">
          Podcasting AI Studio · Powered by PodcastCraft AI
        </p>
      </div>
    </>
  )
}

function Settings() {
  const [health, setHealth] = useState(null)
  useEffect(() => {
    getHealth().then(setHealth).catch(() => setHealth({status:'offline'}))
  }, [])

  return (
    <>
      <Heading title="Settings" description="PodcastCraft AI configuration."/>
      <div className={panel + ' space-y-5'}>
        {[
          ['Backend', health?.status || 'Checking...'],
          ['Database', health?.database || 'Unknown'],
          ['Orchestration', 'n8n + Python'],
          ['Voice engine', 'Kokoro TTS'],
          ['Hosts', 'Alex and Sarah'],
          ['Storage', 'SQLite and local files'],
          ['Supported formats', 'PDF, DOCX, TXT, PPTX']
        ].map(([name,value]) => (
          <div key={name} className="flex justify-between border-b border-zinc-800 pb-4">
            <span className="text-zinc-400">{name}</span>
            <span>{value}</span>
          </div>
        ))}
      </div>
    </>
  )
}

export default function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route element={<MainLayout/>}>
          <Route index element={<WorkspaceDashboard/>}/>
          <Route path="create" element={<PodcastStudio/>}/>
          <Route path="processing/:id" element={<Processing/>}/>
          <Route path="audio" element={<AudioStudioPage/>}/>
          <Route path="audio/:id" element={<AudioStudioPage/>}/>
          <Route path="video" element={<NewVideoStudio/>}/>
          <Route path="library" element={<NewMediaLibrary/>}/>
          <Route path="classroom" element={<SmartClassroom/>}/>
          <Route path="enterprise" element={<EnterpriseStudio/>}/>
          <Route path="activity" element={<ActivityPage/>}/>
          <Route path="settings" element={<NewSettings/>}/>
        </Route>
      </Routes>
    </BrowserRouter>
  )
}
