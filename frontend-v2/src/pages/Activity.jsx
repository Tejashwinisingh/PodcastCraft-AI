import { useState, useEffect, useMemo } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'

import {
  Activity as ActivityIcon,
  CheckCircle,
  LoaderCircle,
  Clock,
  XCircle,
  AlertTriangle,
  Search,
  RefreshCw,
  FileText,
  ArrowRight,
  History
} from 'lucide-react'

import { approveReviewJob, getJobs } from '../services/api'

const panel =
  'rounded-2xl border border-zinc-800 bg-zinc-900/60 p-5'

const statuses = {
  COMPLETED: {
    label: 'Completed',
    color: 'text-emerald-400',
    background: 'bg-emerald-500/10',
    icon: CheckCircle
  },
  PROCESSING: {
    label: 'Processing',
    color: 'text-blue-400',
    background: 'bg-blue-500/10',
    icon: LoaderCircle
  },
  QUEUED: {
    label: 'Queued',
    color: 'text-amber-400',
    background: 'bg-amber-500/10',
    icon: Clock
  },
  FAILED: {
    label: 'Failed',
    color: 'text-red-400',
    background: 'bg-red-500/10',
    icon: XCircle
  },
  REVIEW_REQUIRED: {
    label: 'Review Required',
    color: 'text-orange-400',
    background: 'bg-orange-500/10',
    icon: AlertTriangle
  }
}

function formatDate(value) {
  if (!value) return 'Not available'

  const date = new Date(value)

  return Number.isNaN(date.getTime())
    ? 'Not available'
    : date.toLocaleString()
}

function Status({ value }) {
  const status = statuses[value]

  if (!status) {
    return (
      <span className="text-xs text-zinc-400">
        Unknown
      </span>
    )
  }

  const Icon = status.icon

  return (
    <span className={`inline-flex items-center
      gap-2 rounded-full px-3 py-1 text-xs
      ${status.color} ${status.background}`}>

      <Icon
        size={14}
        className={
          value === 'PROCESSING'
            ? 'animate-spin'
            : ''
        }
      />

      {status.label}
    </span>
  )
}

export default function Activity() {
  const navigate = useNavigate()
  const [searchParams, setSearchParams] = useSearchParams()
  const requestedReviewId = searchParams.get('review')
  const [jobs, setJobs] = useState([])
  const [loading, setLoading] = useState(true)
  const [refreshing, setRefreshing] = useState(false)
  const [error, setError] = useState('')
  const [search, setSearch] = useState('')
  const [filter, setFilter] = useState('ALL')
  const [autoRefresh, setAutoRefresh] = useState(true)
  const [updatedAt, setUpdatedAt] = useState(null)
  const [refreshKey, setRefreshKey] = useState(0)
  const [reviewJobId, setReviewJobId] = useState(null)
  const [reviewDraft, setReviewDraft] = useState(null)
  const [reviewError, setReviewError] = useState('')
  const [reviewSaving, setReviewSaving] = useState(false)

  useEffect(() => {
    let active = true
    let timer

    async function loadJobs() {
      setRefreshing(true)

      try {
        const data = await getJobs(100)

        if (!active) return

        const records = Array.isArray(data)
          ? data
          : data.jobs

        if (!Array.isArray(records)) {
          throw new Error('Invalid job response')
        }

        setJobs(records)
        setUpdatedAt(new Date())
        setError('')

      } catch {
        if (active) {
          setError(
            'Unable to retrieve execution history. ' +
            'Check your backend connection.'
          )
        }
      } finally {
        if (active) {
          setLoading(false)
          setRefreshing(false)

          if (autoRefresh) {
            timer = setTimeout(loadJobs, 10000)
          }
        }
      }
    }

    loadJobs()

    return () => {
      active = false
      clearTimeout(timer)
    }

  }, [autoRefresh, refreshKey])

  const counts = useMemo(() => {
    const result = {}

    Object.keys(statuses).forEach(status => {
      result[status] = jobs.filter(
        job => job.status === status
      ).length
    })

    return result
  }, [jobs])

  const filtered = useMemo(() => {
    const query = search.trim().toLowerCase()

    return jobs
      .filter(job => {
        const matchesStatus =
          filter === 'ALL' || job.status === filter

        const text = [
          job.id,
          job.document_name,
          job.current_stage
        ].filter(Boolean).join(' ').toLowerCase()

        return matchesStatus && text.includes(query)
      })
      .sort((a, b) =>
        (Date.parse(b.created_at) || 0) -
        (Date.parse(a.created_at) || 0)
      )
  }, [jobs, search, filter])

  function beginReview(job) {
    const draft = job.result?.human_review_script ||
      job.result?.suggested_script

    if (!draft?.dialogue?.length) return

    setReviewJobId(job.id)
    setReviewDraft(JSON.parse(JSON.stringify(draft)))
    setReviewError('')
  }

  useEffect(() => {
    if (!requestedReviewId || loading) return

    const job = jobs.find(item => item.id === requestedReviewId)

    if (
      job?.status === 'REVIEW_REQUIRED' &&
      job.result?.suggested_script &&
      !job.result?.privacy_review_required &&
      reviewJobId !== job.id
    ) {
      beginReview(job)
    }
  }, [jobs, loading, requestedReviewId, reviewJobId])

  function closeReview() {
    setReviewJobId(null)
    setReviewDraft(null)
    setReviewError('')

    if (requestedReviewId) {
      setSearchParams(current => {
        const next = new URLSearchParams(current)
        next.delete('review')
        return next
      }, { replace: true })
    }
  }

  async function approveReview(job) {
    if (!reviewDraft || reviewSaving) return

    setReviewSaving(true)
    setReviewError('')

    try {
      const updated = await approveReviewJob(job.id, reviewDraft)
      setJobs(current => current.map(item =>
        item.id === updated.id ? updated : item
      ))
      setReviewJobId(null)
      setReviewDraft(null)
      setUpdatedAt(new Date())
      // Approval resumes the backend job asynchronously. Keep the user on
      // its processing page until audio is persisted, then the completion
      // handler routes to Audio Studio with the autoplay request.
      navigate(`/processing/${job.id}`, { replace: true })
    } catch (requestError) {
      setReviewError(
        requestError.response?.data?.detail ||
        'Approval could not be submitted. Refresh the job and try again.'
      )
    } finally {
      setReviewSaving(false)
    }
  }

  return (
    <div className="space-y-8">

      <div className="flex flex-wrap items-center
        justify-between gap-4">

        <div>
          <div className="mb-3 flex items-center gap-3">
            <ActivityIcon
              size={36}
              className="text-violet-400"
            />

            <h1 className="text-3xl font-bold">
              Activity
            </h1>
          </div>

          <p className="text-zinc-400">
            Monitor your content generation workflow.
          </p>
        </div>

        <button
          type="button"
          disabled={refreshing}
          onClick={() => setRefreshKey(key => key + 1)}
          className="flex items-center gap-2 rounded-xl
            border border-zinc-700 bg-zinc-900
            px-4 py-3 text-sm hover:border-violet-500"
        >
          <RefreshCw
            size={18}
            className={refreshing ? 'animate-spin' : ''}
          />
          Refresh
        </button>

      </div>

      <section className="grid grid-cols-2 gap-4
        xl:grid-cols-5">

        {Object.entries(statuses).map(
          ([key, status]) => {

            const Icon = status.icon

            return (
              <button
                key={key}
                type="button"
                aria-pressed={filter === key}
                onClick={() =>
                  setFilter(current =>
                    current === key ? 'ALL' : key
                  )
                }
                className={`${panel} text-left
                  hover:border-violet-500 ${
                    filter === key
                      ? 'border-violet-500'
                      : ''
                  }`}
              >

                <Icon
                  size={25}
                  className={`mb-4 ${status.color}`}
                />

                <p className="text-sm text-zinc-400">
                  {status.label}
                </p>

                <p className="mt-2 text-3xl font-bold">
                  {loading || error ? '—' : counts[key]}
                </p>

              </button>
            )
          }
        )}

      </section>

      <section className={`${panel} space-y-5`}>

        <div className="flex flex-wrap items-center
          justify-between gap-4">

          <h2 className="flex items-center gap-3
            text-xl font-semibold">

            <History className="text-violet-400"/>
            Execution History
          </h2>

          <label className="flex items-center gap-3
            text-sm text-zinc-400">

            Auto refresh

            <input
              type="checkbox"
              checked={autoRefresh}
              onChange={e =>
                setAutoRefresh(e.target.checked)
              }
              className="h-5 w-5 accent-violet-500"
            />

          </label>

        </div>

        <div className="flex flex-col gap-3 sm:flex-row">

          <div className="flex min-w-0 flex-1
            items-center gap-3 rounded-xl border
            border-zinc-700 bg-zinc-950 px-4 py-3">

            <Search
              size={20}
              className="shrink-0 text-zinc-500"
            />

            <input
              aria-label="Search execution history"
              value={search}
              onChange={e => setSearch(e.target.value)}
              placeholder="Search jobs..."
              className="min-w-0 w-full bg-transparent
                outline-none"
            />

          </div>

          <select
            aria-label="Filter execution status"
            value={filter}
            onChange={e => setFilter(e.target.value)}
            className="rounded-xl border border-zinc-700
              bg-zinc-950 px-4 py-3 text-sm"
          >
            <option value="ALL">All Jobs</option>

            {Object.entries(statuses).map(
              ([key, status]) => (
                <option key={key} value={key}>
                  {status.label}
                </option>
              )
            )}
          </select>

        </div>

        <div className="flex flex-wrap items-center
          justify-between gap-3 text-xs text-zinc-500">

          <span>
            Showing {filtered.length} of {jobs.length}
            {' '}loaded jobs
          </span>

          {updatedAt && (
            <span>
              Last updated: {updatedAt.toLocaleTimeString()}
            </span>
          )}

        </div>

      </section>

      {error && (
        <div role="alert" className="rounded-xl
          border border-red-900 bg-red-500/5
          p-4 text-sm text-red-400">
          {error}

          {jobs.length > 0 && (
            <p className="mt-2">
              Displaying previously loaded records.
            </p>
          )}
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
            Loading execution history...
          </p>

        </div>

      ) : filtered.length === 0 ? (

        <div className={`${panel} py-16 text-center`}>

          <History
            size={56}
            className="mx-auto mb-5 text-zinc-600"
          />

          <h2 className="text-xl font-semibold">
            {error
              ? 'Execution history unavailable'
              : 'No matching executions'}
          </h2>

          <p className="mt-3 text-sm text-zinc-400">
            {error
              ? 'Check your connection and refresh.'
              : 'Generate a podcast or change your filters.'}
          </p>

          <Link
            to="/create"
            className="mt-5 inline-block rounded-xl
              bg-violet-600 px-5 py-3 text-sm"
          >
            Create Podcast
          </Link>

        </div>

      ) : (

        <div className="space-y-4">

          {filtered.map(job => (

            <article key={job.id} className={panel}>

              <div className="flex flex-wrap
                items-center gap-4">

                <div className="rounded-xl
                  bg-violet-500/10 p-3">

                  <FileText
                    size={25}
                    className="text-violet-400"
                  />

                </div>

                <div className="min-w-0 flex-1">

                  <h3 className="break-words font-semibold">
                    {job.document_name || 'Podcast Job'}
                  </h3>

                  <p className="mt-2 text-xs text-zinc-500">
                    ID: {job.id}
                  </p>

                </div>

                <Status value={job.status}/>

              </div>

              <div className="mt-5 grid gap-4
                rounded-xl bg-zinc-950 p-4
                sm:grid-cols-3">

                <div>
                  <p className="text-xs text-zinc-500">
                    Current Stage
                  </p>

                  <p className="mt-2 text-sm">
                    {job.current_stage || 'Not reported'}
                  </p>
                </div>

                <div>
                  <p className="text-xs text-zinc-500">
                    Created At
                  </p>

                  <p className="mt-2 text-sm">
                    {formatDate(job.created_at)}
                  </p>
                </div>

                <div>
                  <p className="text-xs text-zinc-500">
                    Completed At
                  </p>

                  <p className="mt-2 text-sm">
                    {formatDate(job.completed_at)}
                  </p>
                </div>

              </div>

              {job.status === 'FAILED' && (
                <p className="mt-4 text-sm text-red-400">
                  Generation failed. Review the execution.
                </p>
              )}

              {job.status === 'REVIEW_REQUIRED' && (
                <p className="mt-4 text-sm text-amber-400">
                  This execution requires human review.
                </p>
              )}

              {job.status === 'REVIEW_REQUIRED' &&
                job.result?.suggested_script &&
                !job.result?.privacy_review_required && (
                <div className="mt-5">
                  {reviewJobId !== job.id ? (
                    <button
                      type="button"
                      onClick={() => beginReview(job)}
                      className="rounded-xl border border-amber-700
                        bg-amber-500/10 px-4 py-2 text-sm
                        text-amber-300 hover:border-amber-500"
                    >
                      Review script
                    </button>
                  ) : reviewDraft && (
                    <section className="space-y-4 rounded-xl
                      border border-amber-800 bg-zinc-950 p-4"
                      aria-label="Human script review"
                    >
                      <div>
                        <h4 className="font-semibold text-amber-200">
                          Review the script before audio generation
                        </h4>
                        <p className="mt-1 text-xs text-zinc-400">
                          Edit the title or dialogue, then approve to
                          resume this job. Speaker assignments stay fixed.
                        </p>
                      </div>

                      <label className="block text-sm">
                        Title
                        <input
                          value={reviewDraft.title}
                          onChange={event => setReviewDraft(current => ({
                            ...current,
                            title: event.target.value,
                          }))}
                          maxLength={200}
                          className="mt-1 w-full rounded-lg border
                            border-zinc-700 bg-zinc-900 px-3 py-2"
                        />
                      </label>

                      {reviewDraft.dialogue.map((entry, index) => (
                        <label key={`${job.id}-${index}`}
                          className="block text-sm">
                          <span className="text-violet-300">
                            {entry.speaker} · Line {index + 1}
                          </span>
                          <textarea
                            value={entry.text}
                            onChange={event => setReviewDraft(current => ({
                              ...current,
                              dialogue: current.dialogue.map((line, lineIndex) =>
                                lineIndex === index
                                  ? { ...line, text: event.target.value }
                                  : line
                              ),
                            }))}
                            maxLength={4000}
                            rows={3}
                            className="mt-1 w-full rounded-lg border
                              border-zinc-700 bg-zinc-900 px-3 py-2"
                          />
                        </label>
                      ))}

                      {reviewError && (
                        <p role="alert" className="text-sm text-red-400">
                          {reviewError}
                        </p>
                      )}

                      <div className="flex flex-wrap justify-end gap-3">
                        <button
                          type="button"
                          disabled={reviewSaving}
                          onClick={closeReview}
                          className="rounded-xl border border-zinc-700
                            px-4 py-2 text-sm text-zinc-300"
                        >
                          Cancel
                        </button>
                        <button
                          type="button"
                          disabled={reviewSaving ||
                            !reviewDraft.title.trim() ||
                            reviewDraft.dialogue.some(line => !line.text.trim())}
                          onClick={() => approveReview(job)}
                          className="rounded-xl bg-amber-600 px-4 py-2
                            text-sm font-semibold text-white
                            disabled:cursor-not-allowed disabled:opacity-50"
                        >
                          {reviewSaving
                            ? 'Generating approved audio…'
                            : 'Approve and resume audio'}
                        </button>
                      </div>
                    </section>
                  )}
                </div>
              )}

              <div className="mt-5 flex justify-end">

                <Link
                  to={`/processing/${job.id}`}
                  className="inline-flex items-center
                    gap-2 text-sm text-violet-400
                    hover:text-violet-300"
                >
                  View Execution
                  <ArrowRight size={17}/>
                </Link>

              </div>

            </article>
          ))}

        </div>
      )}

      <p className="text-center text-xs text-zinc-500">
        PodcastCraft AI · Execution Monitoring
      </p>

    </div>
  )
}
