import { useState, useRef } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import {
  Mic,
  Video,
  Headphones,
  UploadCloud,
  Sparkles,
  LoaderCircle,
  Users,
  User,
  FileText,
  X,
  Languages,
  Clock,
  Info
} from 'lucide-react'

import { createPodcast } from '../services/api'

const languages = ['English']

const VOICE_MODES = {
  'Dual Host': 'dual',
  'Male Narrator': 'male',
  'Female Narrator': 'female',
}

const voices = [
  {
    name: 'Dual Host',
    description: 'Alex and Sarah',
    icon: Users
  },
  {
    name: 'Male Narrator',
    description: 'Single male voice',
    icon: User
  },
  {
    name: 'Female Narrator',
    description: 'Single female voice',
    icon: User
  }
]

const panel =
  'rounded-2xl border border-zinc-800 bg-zinc-900/60 p-6'

const field =
  'w-full rounded-xl border border-zinc-700 ' +
  'bg-zinc-950 px-4 py-3 text-white outline-none ' +
  'focus:border-violet-500'

export default function PodcastStudio() {
  const navigate = useNavigate()
  const fileInput = useRef(null)

  const [file, setFile] = useState(null)
  const [prompt, setPrompt] = useState(
    'Explain this document in simple English.'
  )
  const [duration, setDuration] = useState(5)
  const [language, setLanguage] = useState('English')
  const [voice, setVoice] = useState('Dual Host')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [dragging, setDragging] = useState(false)

  const supported =
    language === 'English' && Boolean(VOICE_MODES[voice])

  function selectFile(selected) {
    setError('')
    setFile(null)

    if (!selected) return

    if (!/\.(pdf|docx|txt|pptx)$/i.test(selected.name)) {
      setError('Please select a PDF, DOCX, TXT or PPTX file.')
      return
    }

    if (selected.size === 0) {
      setError('The selected document is empty.')
      return
    }

    if (selected.size > 10 * 1024 * 1024) {
      setError('Maximum document size is 10 MB.')
      return
    }

    setFile(selected)
  }

  function removeFile() {
    setFile(null)
    setError('')

    if (fileInput.current) {
      fileInput.current.value = ''
    }
  }

  function handleDrop(event) {
    event.preventDefault()
    setDragging(false)

    if (busy) return

    selectFile(event.dataTransfer.files?.[0])
  }

  async function submit(event) {
    event.preventDefault()

    if (busy) return

    setError('')

    if (!supported) {
      return setError(
        'Please select a valid voice configuration.'
      )
    }

    if (!file) {
      return setError('Please upload a document.')
    }

    if (!prompt.trim()) {
      return setError('Enter podcast instructions.')
    }

    const minutes = Number(duration)

    if (
      !Number.isInteger(minutes) ||
      minutes < 1 ||
      minutes > 30
    ) {
      return setError(
        'Enter a duration between 1 and 30 minutes.'
      )
    }

    setBusy(true)

    try {
      const result = await createPodcast(
        file,
        prompt.trim(),
        minutes,
        VOICE_MODES[voice]
      )

      if (!result.job_id) {
        throw new Error('Missing job ID.')
      }

      navigate(`/processing/${result.job_id}`)

    } catch {
      setError(
        'Unable to submit the podcast. ' +
        'Check recent jobs before retrying.'
      )
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="mx-auto max-w-5xl">

      <div className="mb-8">
        <div className="mb-4 flex items-center gap-3">
          <Mic size={36} className="text-violet-400"/>

          <h1 className="text-3xl font-bold">
            Podcast Studio
          </h1>
        </div>

        <p className="text-zinc-400">
          Create intelligent conversations from
          your documents.
        </p>
      </div>

      <div className="mb-8 rounded-3xl border
        border-violet-900 bg-gradient-to-br
        from-violet-950 to-zinc-950 p-8">

        <Headphones
          size={36}
          className="mb-4 text-violet-400"
        />

        <h2 className="text-3xl font-bold">
          Give your knowledge a voice.
        </h2>

        <p className="mt-3 max-w-xl text-zinc-300">
          Transform documents into engaging
          AI-generated podcasts with natural voices
          and verified content.
        </p>
      </div>

      <div className="mx-auto mb-6 grid max-w-3xl
        grid-cols-2 gap-3">

        <div className="flex items-center justify-center
          gap-2 rounded-xl border border-violet-500
          bg-violet-500/10 p-4 text-violet-300">

          <Headphones size={20}/>
          Audio Podcast
        </div>

        <Link
          to="/video"
          className="flex items-center justify-center
            gap-2 rounded-xl border border-zinc-800
            bg-zinc-900 p-4 text-zinc-400
            hover:border-violet-500 hover:text-white"
        >
          <Video size={20}/>
          Video Podcast
        </Link>

      </div>

      <form
        onSubmit={submit}
        className="mx-auto max-w-3xl space-y-6"
      >

        <fieldset disabled={busy} className="space-y-6">

          <section className={panel}>
            <h2 className="mb-5 flex items-center
              gap-3 text-xl font-semibold">

              <FileText className="text-violet-400"/>
              Source Document
            </h2>

            <label
              onDragOver={event => {
                event.preventDefault()
                if (!busy) setDragging(true)
              }}
              onDragLeave={() => setDragging(false)}
              onDrop={handleDrop}
              className={`flex cursor-pointer flex-col
                items-center rounded-xl border-2
                border-dashed p-8 text-center
                transition-colors ${
                  dragging
                    ? 'border-violet-400 bg-violet-500/10'
                    : 'border-zinc-700 hover:border-violet-500'
                }`}
            >

              <UploadCloud
                size={42}
                className="mb-4 text-violet-400"
              />

              <span className="break-all font-medium">
                {file
                  ? file.name
                  : 'Click or drag your document here'}
              </span>

              <span className="mt-2 text-sm text-zinc-500">
                PDF, DOCX, TXT, PPTX · Maximum 10 MB
              </span>

              <input
                ref={fileInput}
                type="file"
                accept=".pdf,.docx,.txt,.pptx"
                className="sr-only"
                onChange={event => {
                  selectFile(event.target.files?.[0])
                  event.target.value = ''
                }}
              />

            </label>

            {file && (
              <div className="mt-4 flex items-center
                gap-3 rounded-xl bg-zinc-950 p-4">

                <FileText
                  className="shrink-0 text-violet-400"
                />

                <div className="min-w-0 flex-1">
                  <p className="truncate text-sm">
                    {file.name}
                  </p>

                  <p className="text-xs text-zinc-500">
                    {(file.size / 1024).toFixed(1)} KB
                  </p>
                </div>

                <button
                  type="button"
                  aria-label="Remove document"
                  onClick={removeFile}
                >
                  <X size={20}/>
                </button>
              </div>
            )}

          </section>

          <section className={panel}>
            <h2 className="mb-5 text-xl font-semibold">
              Podcast Configuration
            </h2>

            <label className="block">
              <span className="mb-3 block">
                Podcast Instructions
              </span>

              <textarea
                required
                maxLength={2000}
                rows={5}
                className={field}
                value={prompt}
                onChange={e => setPrompt(e.target.value)}
                placeholder="Describe your podcast..."
              />
            </label>

            <p className="mt-2 text-right text-xs
              text-zinc-500">
              {prompt.length}/2000
            </p>

            <div className="mt-6 grid gap-5
              sm:grid-cols-2">

              <label>
                <span className="mb-3 flex items-center gap-2">
                  <Languages size={18}/>
                  Output Language
                </span>

                <select
                  className={field}
                  value={language}
                  onChange={e => setLanguage(e.target.value)}
                >
                  {languages.map(item => (
                    <option key={item} value={item}>
                      {item === 'English'
                        ? item
                        : `${item}`}
                    </option>
                  ))}
                </select>
              </label>

              <label>
                <span className="mb-3 flex items-center gap-2">
                  <Clock size={18}/>
                  Duration (Minutes)
                </span>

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
              Voice Configuration
            </h2>

            <div className="grid gap-3 sm:grid-cols-3">

              {voices.map(({ name, description, icon: Icon }) => (
                <button
                  key={name}
                  type="button"
                  aria-pressed={voice === name}
                  onClick={() => setVoice(name)}
                  className={`rounded-xl border p-4
                    text-left transition-colors ${
                      voice === name
                        ? 'border-violet-500 bg-violet-500/10'
                        : 'border-zinc-700 hover:border-zinc-500'
                    }`}
                >

                  <Icon className="mb-3 text-violet-400"/>

                  <p className="font-medium">{name}</p>

                  <p className="mt-2 text-xs text-zinc-400">
                    {description}
                  </p>

                  

                </button>
              ))}

            </div>
          </section>

        </fieldset>

        {!supported && (
          <div className="flex items-start gap-3
            rounded-xl border border-amber-900
            bg-amber-500/5 p-4 text-sm text-amber-300">

            <Info size={20} className="shrink-0"/>

            <p>
              Please select a valid English voice configuration.
</p>
          </div>
        )}

        {error && (
          <p role="alert" className="rounded-xl
            border border-red-900 bg-red-500/10
            p-4 text-sm text-red-400">
            {error}
          </p>
        )}

        <button
          type="submit"
          disabled={busy || !supported}
          className="flex w-full items-center justify-center
            gap-3 rounded-xl bg-violet-600 py-4
            font-semibold hover:bg-violet-500"
        >
          {busy
            ? <LoaderCircle className="animate-spin"/>
            : <Sparkles size={20}/>}

          {busy
            ? 'Submitting your podcast...'
            : 'Generate Audio Podcast'}
        </button>

        <p className="text-center text-xs text-zinc-500">
          PodcastCraft AI · Intelligent Content Platform
        </p>

      </form>
    </div>
  )
}
