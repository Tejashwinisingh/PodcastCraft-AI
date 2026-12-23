import { useEffect, useState, useCallback } from 'react'
import { Link } from 'react-router-dom'
import {
  Mic,
  GraduationCap,
  Building2,
  Headphones,
  AudioWaveform,
  Clock,
  Sparkles,
  ArrowRight,
  RefreshCw,
  PlayCircle,
  Activity,
  Database,
  Server,
  Cpu,
  LoaderCircle
} from 'lucide-react'

import {
  getHealth,
  getPodcasts,
  getJobs
} from '../services/api'

const studios = [
  {
    title: 'Podcast Studio',
    description:
      'Transform documents into engaging audio and video podcasts.',
    path: '/create',
    icon: Mic,
    color: 'text-violet-400',
    background: 'bg-violet-500/10',
    border: 'hover:border-violet-500',
    action: 'Create Podcast'
  },
  {
    title: 'Smart Classroom',
    description:
      'Create educational experiences from Nursery to Class 12.',
    path: '/classroom',
    icon: GraduationCap,
    color: 'text-blue-400',
    background: 'bg-blue-500/10',
    border: 'hover:border-blue-500',
    action: 'Configure Lesson'
  },
  {
    title: 'Enterprise Studio',
    description:
      'Configure employee training and corporate learning content.',
    path: '/enterprise',
    icon: Building2,
    color: 'text-emerald-400',
    background: 'bg-emerald-500/10',
    border: 'hover:border-emerald-500',
    action: 'Configure Training'
  }
]

const panel =
  'rounded-2xl border border-zinc-800 bg-zinc-900/60 p-5'

function Status({ value }) {
  const colors = {
    COMPLETED: 'text-emerald-400 bg-emerald-500/10',
    PROCESSING: 'text-blue-400 bg-blue-500/10',
    QUEUED: 'text-amber-400 bg-amber-500/10',
    FAILED: 'text-red-400 bg-red-500/10',
    REVIEW_REQUIRED: 'text-orange-400 bg-orange-500/10'
  }

  return (
    <span className={`rounded-full px-3 py-1 text-xs
      ${colors[value] || 'bg-zinc-800 text-zinc-400'}`}>
      {value?.replaceAll('_', ' ') || 'UNKNOWN'}
    </span>
  )
}

function ServiceStatus({ name, icon: Icon, online }) {
  return (
    <div className="flex items-center justify-between
      gap-3 border-b border-zinc-800 py-4 last:border-0">

      <div className="flex items-center gap-3">
        <Icon size={19} className="text-zinc-400"/>
        <span className="text-sm">{name}</span>
      </div>

      <div className="flex items-center gap-2">
        <span className={`h-2 w-2 rounded-full ${
          online === true
            ? 'bg-emerald-400'
            : online === false
              ? 'bg-red-400'
              : 'bg-zinc-500'
        }`}/>

        <span className="text-xs text-zinc-400">
          {online === true
            ? 'Available'
            : online === false
              ? 'Unavailable'
              : 'Unknown'}
        </span>
      </div>
    </div>
  )
}

export default function Dashboard() {
  const [health, setHealth] = useState(null)
  const [podcasts, setPodcasts] = useState(null)
  const [jobs, setJobs] = useState(null)
  const [loading, setLoading] = useState(true)
  const [errors, setErrors] = useState([])
  const [updatedAt, setUpdatedAt] = useState(null)

  const refresh = useCallback(async () => {
    setLoading(true)
    setErrors([])

    const results = await Promise.allSettled([
      getHealth(),
      getPodcasts(),
      getJobs(5)
    ])

    const failures = []

    if (results[0].status === 'fulfilled') {
      setHealth(results[0].value)
    } else {
      setHealth(null)
      failures.push('System status')
    }

    if (results[1].status === 'fulfilled') {
      setPodcasts(results[1].value)
    } else {
      setPodcasts(null)
      failures.push('Podcast library')
    }

    if (results[2].status === 'fulfilled') {
      setJobs(results[2].value)
    } else {
      setJobs(null)
      failures.push('Recent jobs')
    }

    setErrors(failures)
    setUpdatedAt(new Date())
    setLoading(false)
  }, [])

  useEffect(() => {
    refresh()
  }, [refresh])

  const recentPodcasts =
    podcasts?.podcasts?.slice(0, 5) || []

  const recentJobs =
    jobs?.jobs?.slice(0, 5) || []

  const statistics = [
    {
      label: 'Total Podcasts',
      value: podcasts?.total,
      icon: Headphones,
      color: 'text-violet-400'
    },
    {
      label: 'Processing',
      value: health?.processing_jobs,
      icon: AudioWaveform,
      color: 'text-blue-400'
    },
    {
      label: 'Queued Jobs',
      value: health?.queued_jobs,
      icon: Clock,
      color: 'text-amber-400'
    }
  ]

  return (
    <div className="space-y-8">

      <div className="flex flex-wrap items-center
        justify-between gap-4">

        <div>
          <h1 className="text-2xl font-bold md:text-3xl">
            Welcome to PodcastCraft AI
          </h1>

          <p className="mt-2 text-sm text-zinc-400">
            Your intelligent content workspace.
          </p>
        </div>

        <button
          type="button"
          disabled={loading}
          onClick={refresh}
          className="flex items-center gap-2 rounded-xl
            border border-zinc-800 bg-zinc-900
            px-4 py-3 text-sm hover:border-violet-500"
        >
          <RefreshCw
            size={16}
            className={loading ? 'animate-spin' : ''}
          />
          Refresh
        </button>

      </div>

      <section className="relative overflow-hidden
        rounded-3xl border border-violet-900
        bg-gradient-to-br from-violet-950
        via-[#1b122c] to-zinc-950 p-8 md:p-10">

        <Sparkles
          size={36}
          className="mb-5 text-violet-400"
        />

        <h2 className="text-3xl font-bold md:text-5xl">
          Create. Learn. Train.
        </h2>

        <p className="mt-4 max-w-2xl leading-relaxed
          text-zinc-300">

          Transform your knowledge into intelligent
          conversations, educational experiences
          and professional training content.
        </p>

        <Link
          to="/create"
          className="mt-6 inline-flex items-center
            gap-2 rounded-xl bg-violet-600
            px-5 py-3 font-medium hover:bg-violet-500"
        >
          <Mic size={18}/>
          Create Podcast
          <ArrowRight size={18}/>
        </Link>

      </section>

      {errors.length > 0 && (
        <div role="alert" className="rounded-xl
          border border-amber-900 bg-amber-500/5
          p-4 text-sm text-amber-300">

          Unable to load: {errors.join(', ')}.
          Other available sections remain accessible.
        </div>
      )}

      <section className="grid gap-4 sm:grid-cols-3">

        {statistics.map(
          ({ label, value, icon: Icon, color }) => (
            <div key={label} className={panel}>

              <Icon className={`mb-4 ${color}`}/>

              <p className="text-sm text-zinc-400">
                {label}
              </p>

              <p className="mt-2 text-3xl font-bold">
                {value ?? '—'}
              </p>

            </div>
          )
        )}

      </section>

      <section>

        <h2 className="mb-5 text-xl font-semibold">
          Explore Your Studios
        </h2>

        <div className="grid gap-4 xl:grid-cols-3">

          {studios.map(
            ({
              title,
              description,
              path,
              icon: Icon,
              color,
              background,
              border,
              action
            }) => (

              <Link
                key={path}
                to={path}
                className={`${panel} ${border}
                  flex flex-col transition-colors`}
              >

                <div className={`mb-5 w-fit
                  rounded-xl p-3 ${background}`}>
                  <Icon size={30} className={color}/>
                </div>

                <h3 className="text-xl font-semibold">
                  {title}
                </h3>

                <p className="mb-6 mt-3 flex-1
                  text-sm leading-relaxed text-zinc-400">
                  {description}
                </p>

                <div className={`flex items-center
                  justify-between text-sm ${color}`}>
                  {action}
                  <ArrowRight size={18}/>
                </div>

              </Link>
            )
          )}

        </div>
      </section>

      <div className="grid gap-6 xl:grid-cols-2">

        <section className={panel}>

          <div className="mb-5 flex items-center
            justify-between gap-3">

            <h2 className="text-lg font-semibold">
              Recent Creations
            </h2>

            <Link
              to="/library"
              className="text-sm text-violet-400"
            >
              View Library
            </Link>

          </div>

          {loading && !podcasts ? (
            <LoaderCircle className="animate-spin
              text-violet-400"/>
          ) : !podcasts ? (
            <p className="text-sm text-zinc-500">
              Library currently unavailable.
            </p>
          ) : recentPodcasts.length === 0 ? (
            <p className="text-sm text-zinc-500">
              No podcasts yet. Create your first podcast.
            </p>
          ) : (

            recentPodcasts.map(podcast => (

              <Link
                key={podcast.id}
                to={`/audio/${podcast.id}`}
                className="flex items-center gap-3
                  border-b border-zinc-800 py-4
                  last:border-0 hover:text-violet-300"
              >

                <div className="rounded-xl
                  bg-violet-500/10 p-3">

                  <Headphones
                    size={20}
                    className="text-violet-400"
                  />

                </div>

                <div className="min-w-0 flex-1">

                  <p className="truncate font-medium">
                    {podcast.title || 'Untitled Podcast'}
                  </p>

                  <p className="mt-1 truncate
                    text-xs text-zinc-500">
                    {podcast.document_name}
                  </p>

                </div>

                {podcast.audio_available ? (
                  <PlayCircle
                    size={23}
                    className="shrink-0 text-violet-400"
                  />
                ) : (
                  <Status value={podcast.status}/>
                )}

              </Link>
            ))
          )}

        </section>

        <section className={panel}>

          <div className="mb-5 flex items-center gap-3">
            <Activity className="text-violet-400"/>

            <h2 className="text-lg font-semibold">
              Recent Activity
            </h2>
          </div>

          {loading && !jobs ? (
            <LoaderCircle className="animate-spin
              text-violet-400"/>
          ) : !jobs ? (
            <p className="text-sm text-zinc-500">
              Job history currently unavailable.
            </p>
          ) : recentJobs.length === 0 ? (
            <p className="text-sm text-zinc-500">
              No generation jobs yet.
            </p>
          ) : (

            recentJobs.map(job => (

              <Link
                key={job.id}
                to={`/processing/${job.id}`}
                className="flex flex-wrap items-center
                  justify-between gap-3 border-b
                  border-zinc-800 py-4 last:border-0"
              >

                <div className="min-w-0 flex-1">

                  <p className="truncate text-sm font-medium">
                    {job.document_name || 'Podcast Job'}
                  </p>

                  <p className="mt-1 text-xs text-zinc-500">
                    {job.current_stage || 'Generation job'}
                  </p>

                </div>

                <Status value={job.status}/>

              </Link>
            ))
          )}

        </section>

      </div>

      <section className={panel}>

        <h2 className="mb-2 text-lg font-semibold">
          System Status
        </h2>

        <ServiceStatus
          name="Backend API"
          icon={Server}
          online={health
            ? health.status === 'healthy'
            : loading ? undefined : false}
        />

        <ServiceStatus
          name="SQLite Database"
          icon={Database}
          online={health?.database === undefined
            ? undefined
            : health.database === 'connected'}
        />

        <ServiceStatus
          name="Generation Worker"
          icon={Cpu}
          online={health?.worker_running}
        />

        {updatedAt && (
          <p className="mt-4 text-xs text-zinc-500">
            Last checked: {updatedAt.toLocaleTimeString()}
          </p>
        )}

      </section>

      <footer className="border-t border-zinc-800
        py-5 text-center text-xs text-zinc-500">

        PodcastCraft AI · Multi-Agent Content Platform

      </footer>

    </div>
  )
}
