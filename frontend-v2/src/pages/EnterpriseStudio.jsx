import { useState, useRef } from 'react'
import { useNavigate } from 'react-router-dom'
import {
  Building2,
  Briefcase,
  Video,
  Headphones,
  Presentation,
  UploadCloud,
  Sparkles,
  ShieldCheck,
  Users,
  LoaderCircle
} from 'lucide-react'

import { createPodcast } from '../services/api'

const trainingTypes = [
  'Employee Onboarding',
  'Technical Training',
  'Compliance Training',
  'Product Training',
  'Company Policy',
  'Business Report Summary',
  'Leadership Development',
  'Sales Training'
]

const audiences = [
  'New Employees',
  'All Employees',
  'Technical Teams',
  'Managers',
  'Sales Teams',
  'Customers'
]

const languages = ['English']

const formats = [
  {
    name: 'Training Video',
    icon: Video,
    description: 'Visual employee training'
  },
  {
    name: 'Audio Training',
    icon: Headphones,
    description: 'Professional audio lessons'
  },
  {
    name: 'Business Presentation',
    icon: Presentation,
    description: 'Structured visual content'
  }
]

const panel =
  'rounded-2xl border border-zinc-800 bg-zinc-900/60 p-6'

const field =
  'w-full rounded-xl border border-zinc-700 ' +
  'bg-zinc-950 px-4 py-3 text-white outline-none ' +
  'focus:border-violet-500'

const voices = [
  ['dual', 'Alex and Sarah'],
  ['male', 'Alex only'],
  ['female', 'Sarah only'],
]

export default function EnterpriseStudio() {
  const navigate = useNavigate()
  const [voice, setVoice] = useState('dual')
  const [busy, setBusy] = useState(false)
  const [training, setTraining] =
    useState('Employee Onboarding')

  const [audience, setAudience] =
    useState('New Employees')

  const [topic, setTopic] = useState('')
  const [language, setLanguage] = useState('English')
  const [duration, setDuration] = useState(10)
  const [format, setFormat] = useState('Training Video')
  const [file, setFile] = useState(null)
  const [error, setError] = useState('')
  const [quiz, setQuiz] = useState(true)
  const [summary, setSummary] = useState(true)
  const fileInput = useRef(null)

  function handleFile(event) {
    const selected = event.target.files?.[0]

    setError('')
    setFile(null)

    if (!selected) return

    if (selected.size > 10 * 1024 * 1024) {
      setError('Maximum file size is 10 MB.')
      event.target.value = ''
      return
    }

    if (!/\.(pdf|docx|txt|pptx)$/i.test(selected.name)) {
      setError('Unsupported document format.')
      event.target.value = ''
      return
    }

    setFile(selected)
  }

  async function submit(event) {
    event.preventDefault()

    if (busy) return

    if (!file) {
      setError('Upload a company document. Training is created only from that file.')
      return
    }

    if (!topic.trim()) {
      setError('Enter the training topic and objectives.')
      return
    }

    const minutes = Number(duration)

    if (!Number.isInteger(minutes) || minutes < 1 || minutes > 30) {
      setError('Enter a duration between 1 and 30 minutes.')
      return
    }

    const prompt = [
      'Studio: enterprise',
      `Training Type: ${training}`,
      `Audience: ${audience}`,
      `Topic: ${topic.trim()}`,
      `Format: ${format}`,
      'Write a professional English training script grounded only in the uploaded document.',
      quiz ? 'Close with one assessment question taken from the document.' : '',
      summary ? 'End with key points that are stated in the document.' : '',
      'Do not invent statistics or facts that are not in the document.',
    ].filter(Boolean).join('\n')

    setBusy(true)
    setError('')

    try {
      const result = await createPodcast(file, prompt, minutes, voice)

      if (!result.job_id) {
        throw new Error('Missing job ID.')
      }

      navigate(`/processing/${result.job_id}`)
    } catch {
      setError('Unable to submit the training. Check the backend and n8n, then review Activity before retrying.')
    } finally {
      setBusy(false)
    }
  }

  function removeFile() {
    setFile(null)
    setError('')

    if (fileInput.current) {
      fileInput.current.value = ''
    }
  }

  return (
    <div className="mx-auto max-w-5xl">

      <div className="mb-8">
        <div className="mb-4 flex items-center gap-3">
          <Building2
            size={36}
            className="text-emerald-400"
          />

          <h1 className="text-3xl font-bold">
            Enterprise Studio
          </h1>
        </div>

        <p className="text-zinc-400">
          AI-powered content for workplace learning
          and employee development.
        </p>
      </div>

      <div className="mb-8 rounded-3xl border
        border-emerald-900 bg-gradient-to-br
        from-emerald-950 to-zinc-950 p-8">

        <Briefcase
          size={36}
          className="mb-4 text-emerald-400"
        />

        <h2 className="text-3xl font-bold">
          Empower your workforce.
        </h2>

        <p className="mt-4 max-w-xl text-zinc-300">
          Transform company documents, policies and
          technical knowledge into engaging training
          experiences.
        </p>

        <div className="mt-6 flex flex-wrap gap-3">
          <span className="rounded-full bg-emerald-500/10
            px-4 py-2 text-sm text-emerald-300">
            Corporate Learning
          </span>

          <span className="rounded-full bg-emerald-500/10
            px-4 py-2 text-sm text-emerald-300">
            Employee Development
          </span>
        </div>
      </div>

      <form
        className="mx-auto max-w-3xl space-y-6"
        onSubmit={submit}
      >

        <section className={panel}>
          <h2 className="mb-6 flex items-center
            gap-3 text-xl font-semibold">
            <Users className="text-emerald-400"/>
            Training Details
          </h2>

          <div className="grid gap-5 sm:grid-cols-2">

            <label className="space-y-2">
              <span>Training Type</span>

              <select
                className={field}
                value={training}
                onChange={e => setTraining(e.target.value)}
              >
                {trainingTypes.map(item => (
                  <option key={item}>{item}</option>
                ))}
              </select>
            </label>

            <label className="space-y-2">
              <span>Target Audience</span>

              <select
                className={field}
                value={audience}
                onChange={e => setAudience(e.target.value)}
              >
                {audiences.map(item => (
                  <option key={item}>{item}</option>
                ))}
              </select>
            </label>

            <label className="space-y-2 sm:col-span-2">
              <span>Training Topic and Objectives</span>

              <textarea
                required
                rows={4}
                maxLength={2000}
                className={field}
                value={topic}
                placeholder="Example: Explain company policies to new employees."
                onChange={e => setTopic(e.target.value)}
              />
            </label>

            <label className="space-y-2">
              <span>Output Language</span>

              <select
                className={field}
                value={language}
                onChange={e => setLanguage(e.target.value)}
              >
                {languages.map(item => (
                  <option key={item}>{item}</option>
                ))}
              </select>
            </label>

            <label className="space-y-2">
              <span>Narrators</span>

              <select
                className={field}
                value={voice}
                onChange={e => setVoice(e.target.value)}
              >
                {voices.map(([value, label]) => (
                  <option key={value} value={value}>{label}</option>
                ))}
              </select>
            </label>

            <label className="space-y-2">
              <span>Duration (Minutes)</span>

              <input
                type="number"
                min="1"
                max="30"
                step="1"
                required
                className={field}
                value={duration}
                onChange={e => setDuration(e.target.value)}
              />
            </label>

          </div>
        </section>

        <section className={panel}>
          <h2 className="mb-5 text-xl font-semibold">
            Output Format
          </h2>

          <div className="grid gap-3 sm:grid-cols-3">
            {formats.map(({ name, icon: Icon, description }) => (
              <button
                type="button"
                key={name}
                aria-pressed={format === name}
                onClick={() => setFormat(name)}
                className={`rounded-xl border p-4 text-left
                  transition-colors ${
                    format === name
                      ? 'border-emerald-500 bg-emerald-500/10'
                      : 'border-zinc-700 hover:border-zinc-500'
                  }`}
              >
                <Icon className="mb-3 text-emerald-400"/>

                <p className="font-medium">{name}</p>

                <p className="mt-2 text-xs text-zinc-400">
                  {description}
                </p>
              </button>
            ))}
          </div>
        </section>

        <section className={panel}>
          <h2 className="mb-5 text-xl font-semibold">
            Company Documents
          </h2>

          <label className="flex cursor-pointer flex-col
            items-center rounded-xl border-2 border-dashed
            border-zinc-700 p-8 text-center
            hover:border-emerald-500">

            <UploadCloud
              size={40}
              className="mb-4 text-emerald-400"
            />

            <span className="break-all">
              {file ? file.name : 'Upload company document'}
            </span>

            <span className="mt-2 text-sm text-zinc-500">
              PDF, DOCX, TXT, PPTX · Maximum 10 MB
            </span>

            <input
              ref={fileInput}
              type="file"
              accept=".pdf,.docx,.txt,.pptx"
              className="sr-only"
              onChange={handleFile}
            />
          </label>

          {file && (
            <button
              type="button"
              onClick={removeFile}
              className="mt-3 text-sm text-emerald-400"
            >
              Remove document
            </button>
          )}

          {error && (
            <p role="alert" className="mt-3 text-red-400">
              {error}
            </p>
          )}

          <div className="mt-5 flex items-start gap-3
            rounded-xl bg-zinc-950 p-4">

            <ShieldCheck
              className="shrink-0 text-emerald-400"
            />

            <p className="text-sm text-zinc-400">
              The document stays in the existing approval
              and privacy pipeline. Video is rendered later
              from the approved audio.
            </p>
          </div>
        </section>

        <section className={panel}>
          <h2 className="mb-5 text-xl font-semibold">
            Training Enhancements
          </h2>

          <label className="mb-4 flex items-center
            justify-between gap-4">
            Include assessment quiz

            <input
              type="checkbox"
              checked={quiz}
              onChange={e => setQuiz(e.target.checked)}
              className="h-5 w-5 accent-emerald-500"
            />
          </label>

          <label className="flex items-center
            justify-between gap-4">
            Include key takeaways

            <input
              type="checkbox"
              checked={summary}
              onChange={e => setSummary(e.target.checked)}
              className="h-5 w-5 accent-emerald-500"
            />
          </label>
        </section>

        <button
          type="submit"
          disabled={busy}
          className="flex w-full items-center justify-center
            gap-3 rounded-xl bg-emerald-600 py-4 font-semibold
            disabled:opacity-60"
        >
          {busy
            ? <LoaderCircle size={20} className="animate-spin"/>
            : <Sparkles size={20}/>}
          Generate Training Content
        </button>

        <p className="text-center text-sm text-zinc-500">
          This creates the approved audio training.
          Open Video Studio afterwards to render the presentation.
        </p>

      </form>
    </div>
  )
}
