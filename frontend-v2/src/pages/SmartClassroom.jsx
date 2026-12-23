import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import {
  GraduationCap,
  BookOpen,
  Video,
  Headphones,
  Presentation,
  UploadCloud,
  Sparkles,
  Brain,
  CircleHelp,
  LoaderCircle
} from 'lucide-react'

import { createPodcast } from '../services/api'

const classes = [
  'Nursery',
  'LKG',
  'UKG',
  ...Array.from(
    { length: 12 },
    (_, i) => `Class ${i + 1}`
  )
]

const languages = ['English']

function getSubjects(grade) {
  if (['Nursery', 'LKG', 'UKG'].includes(grade)) {
    return [
      'Alphabet',
      'Numbers',
      'Shapes',
      'Colours',
      'Rhymes',
      'General Awareness'
    ]
  }

  const level = Number(grade.replace('Class ', ''))

  if (level <= 5) {
    return [
      'Mathematics',
      'English',
      'Environmental Studies',
      'Science',
      'General Knowledge',
      'Computer Basics'
    ]
  }

  if (level <= 10) {
    return [
      'Mathematics',
      'Science',
      'English',
      'Social Science',
      'Computer Science',
    ]
  }

  return [
    'Mathematics',
    'Physics',
    'Chemistry',
    'Biology',
    'Computer Science',
    'English',
    'Economics',
    'Accountancy',
    'Business Studies',
    'History',
    'Political Science'
  ]
}

const formats = [
  {
    name: 'Animated Lesson',
    description: 'Learn through educational animations.',
    icon: Video
  },
  {
    name: 'Audio Lesson',
    description: 'Listen to narrated explanations.',
    icon: Headphones
  },
  {
    name: 'Visual Explanation',
    description: 'Understand concepts through diagrams.',
    icon: Presentation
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

export default function SmartClassroom() {
  const navigate = useNavigate()
  const [grade, setGrade] = useState('Class 5')
  const [subject, setSubject] = useState('Science')
  const [topic, setTopic] = useState('')
  const [language, setLanguage] = useState('English')
  const [duration, setDuration] = useState(5)
  const [format, setFormat] = useState('Animated Lesson')
  const [voice, setVoice] = useState('dual')
  const [file, setFile] = useState(null)
  const [quiz, setQuiz] = useState(true)
  const [examples, setExamples] = useState(true)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  function changeGrade(value) {
    setGrade(value)
    setSubject('')
  }

  function handleFile(event) {
    const selected = event.target.files?.[0]

    setError('')

    if (!selected) {
      setFile(null)
      return
    }

    if (selected.size > 10 * 1024 * 1024) {
      setError('Maximum file size is 10 MB.')
      setFile(null)
      event.target.value = ''
      return
    }

    if (!/\.(pdf|docx|txt|pptx)$/i.test(selected.name)) {
      setError('Unsupported document format.')
      setFile(null)
      event.target.value = ''
      return
    }

    setFile(selected)
  }

  async function submit(event) {
    event.preventDefault()

    if (busy) return

    if (!file) {
      setError('Upload a PDF, DOCX, TXT, or PPTX. The lesson is created from that document.')
      return
    }

    if (!subject || !topic.trim()) {
      setError('Choose a subject and enter a lesson topic.')
      return
    }

    const minutes = Number(duration)

    if (!Number.isInteger(minutes) || minutes < 1 || minutes > 30) {
      setError('Enter a duration between 1 and 30 minutes.')
      return
    }

    const prompt = [
      'Studio: classroom',
      `Grade: ${grade}`,
      `Subject: ${subject}`,
      `Topic: ${topic.trim()}`,
      `Format: ${format}`,
      'Write an age-appropriate English lesson grounded only in the uploaded document.',
      quiz ? 'Close with one practice question taken from the document.' : '',
      examples ? 'Use an example that appears in the document.' : '',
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
      setError('Unable to submit the lesson. Check the backend and n8n, then review Activity before retrying.')
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="mx-auto max-w-5xl">

      <div className="mb-8">
        <div className="mb-4 flex items-center gap-3">
          <GraduationCap
            size={36}
            className="text-violet-400"
          />

          <h1 className="text-3xl font-bold">
            Smart Classroom
          </h1>
        </div>

        <p className="text-zinc-400">
          Transform academic concepts into engaging
          educational experiences.
        </p>
      </div>

      <div className="mb-8 rounded-3xl border
        border-violet-900 bg-gradient-to-br
        from-violet-950 to-zinc-950 p-8">

        <Sparkles
          size={32}
          className="mb-4 text-violet-400"
        />

        <h2 className="text-3xl font-bold">
          Learning beyond textbooks.
        </h2>

        <p className="mt-3 max-w-xl text-zinc-300">
          Configure age-appropriate lessons with
          narration, animations, examples and quizzes.
        </p>

        <span className="mt-5 inline-block rounded-full
          bg-violet-500/15 px-4 py-2 text-sm
          text-violet-300">
          Nursery to Class 12
        </span>
      </div>

      <form
        className="mx-auto max-w-3xl space-y-6"
        onSubmit={submit}
      >

        <section className={panel}>
          <h2 className="mb-6 flex items-center
            gap-2 text-xl font-semibold">
            <BookOpen className="text-violet-400"/>
            Lesson Details
          </h2>

          <div className="grid gap-5 sm:grid-cols-2">

            <label className="space-y-2">
              <span>Select Class</span>

              <select
                className={field}
                value={grade}
                onChange={e => changeGrade(e.target.value)}
              >
                {classes.map(item => (
                  <option key={item}>{item}</option>
                ))}
              </select>
            </label>

            <label className="space-y-2">
              <span>Select Subject</span>

              <select
                required
                className={field}
                value={subject}
                onChange={e => setSubject(e.target.value)}
              >
                <option value="">Select subject</option>

                {getSubjects(grade).map(item => (
                  <option key={item}>{item}</option>
                ))}
              </select>
            </label>

            <label className="space-y-2 sm:col-span-2">
              <span>Lesson Topic</span>

              <textarea
                required
                rows={3}
                maxLength={500}
                className={field}
                placeholder="Example: Explain the Solar System"
                value={topic}
                onChange={e => setTopic(e.target.value)}
              />
            </label>

            <label className="space-y-2">
              <span>Language</span>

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
            Learning Format
          </h2>

          <div className="grid gap-3 sm:grid-cols-3">
            {formats.map(({ name, description, icon: Icon }) => (
              <button
                type="button"
                key={name}
                aria-pressed={format === name}
                onClick={() => setFormat(name)}
                className={`rounded-xl border p-4 text-left
                  transition-colors ${
                    format === name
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

        <section className={panel}>
          <h2 className="mb-5 text-xl font-semibold">
            Study Material
          </h2>

          <label className="flex cursor-pointer flex-col
            items-center rounded-xl border-2 border-dashed
            border-zinc-700 p-8 text-center
            hover:border-violet-500">

            <UploadCloud
              size={36}
              className="mb-4 text-violet-400"
            />

            <span className="break-all">
              {file ? file.name : 'Upload study material'}
            </span>

            <span className="mt-2 text-sm text-zinc-500">
              Required · PDF, DOCX, TXT, PPTX · Max 10 MB
            </span>

            <input
              type="file"
              accept=".pdf,.docx,.txt,.pptx"
              className="sr-only"
              onChange={handleFile}
            />
          </label>

          {file && (
            <button
              type="button"
              className="mt-3 text-sm text-violet-400"
              onClick={() => setFile(null)}
            >
              Remove selected material
            </button>
          )}

          {error && (
            <p role="alert" className="mt-3 text-red-400">
              {error}
            </p>
          )}
        </section>

        <section className={panel}>
          <h2 className="mb-5 text-xl font-semibold">
            Learning Enhancements
          </h2>

          <label className="mb-4 flex cursor-pointer
            items-center gap-3">

            <CircleHelp className="text-violet-400"/>

            <span className="flex-1">
              Include practice quiz
            </span>

            <input
              type="checkbox"
              checked={quiz}
              onChange={e => setQuiz(e.target.checked)}
              className="h-5 w-5 accent-violet-500"
            />
          </label>

          <label className="flex cursor-pointer
            items-center gap-3">

            <Brain className="text-violet-400"/>

            <span className="flex-1">
              Include real-world examples
            </span>

            <input
              type="checkbox"
              checked={examples}
              onChange={e => setExamples(e.target.checked)}
              className="h-5 w-5 accent-violet-500"
            />
          </label>
        </section>

        <button
          type="submit"
          disabled={busy}
          className="flex w-full items-center justify-center
            gap-3 rounded-xl bg-violet-600 py-4 font-semibold
            disabled:opacity-60"
        >
          {busy
            ? <LoaderCircle size={20} className="animate-spin"/>
            : <Sparkles size={20}/>}
          Generate Lesson
        </button>

        <p className="text-center text-sm text-zinc-500">
          This creates the approved audio lesson.
          Open Video Studio afterwards to render the classroom video.
        </p>

      </form>
    </div>
  )
}
