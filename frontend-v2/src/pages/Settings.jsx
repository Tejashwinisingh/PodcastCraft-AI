import { useState, useEffect } from 'react'

import {
  Settings as SettingsIcon,
  Activity,
  Server,
  Database,
  Cpu,
  Brain,
  Languages,
  ShieldCheck,
  HardDrive,
  RefreshCw,
  AudioWaveform,
  Info,
  CheckCircle,
  AlertTriangle,
  Workflow
} from 'lucide-react'

import { getHealth } from '../services/api'

const panel =
  'rounded-2xl border border-zinc-800 bg-zinc-900/60 p-6'

function Section({ title, description, icon: Icon, children }) {
  return (
    <section className={panel}>

      <div className="mb-6 flex items-start gap-4">

        <div className="rounded-xl bg-violet-500/10 p-3">
          <Icon size={24} className="text-violet-400"/>
        </div>

        <div>
          <h2 className="text-xl font-semibold">
            {title}
          </h2>

          {description && (
            <p className="mt-2 text-sm text-zinc-400">
              {description}
            </p>
          )}
        </div>

      </div>

      {children}

    </section>
  )
}

function DetailRow({ label, value }) {
  return (
    <div className="flex flex-wrap items-center
      justify-between gap-3 border-b
      border-zinc-800 py-4 last:border-0">

      <span className="text-sm text-zinc-400">
        {label}
      </span>

      <span className="break-words text-sm font-medium">
        {value}
      </span>

    </div>
  )
}

function HealthRow({ label, icon: Icon, status }) {
  return (
    <div className="flex items-center justify-between
      gap-3 border-b border-zinc-800 py-4
      last:border-0">

      <div className="flex items-center gap-3">

        <Icon size={20} className="text-zinc-400"/>

        <span className="text-sm">{label}</span>

      </div>

      <div className="flex items-center gap-2">

        <span className={`h-2.5 w-2.5 rounded-full ${
          status === true
            ? 'bg-emerald-400'
            : status === false
              ? 'bg-red-400'
              : 'bg-zinc-500'
        }`}/>

        <span className={`text-xs ${
          status === true
            ? 'text-emerald-400'
            : status === false
              ? 'text-red-400'
              : 'text-zinc-400'
        }`}>

          {status === true
            ? 'Available'
            : status === false
              ? 'Unavailable'
              : 'Unknown'}

        </span>

      </div>

    </div>
  )
}

const languages = ['English']

const agents = [
  {
    name: 'Supervisor Agent',
    description: 'Coordinates the generation workflow.'
  },
  {
    name: 'Document Reader Agent',
    description: 'Extracts content from uploaded documents.'
  },
  {
    name: 'Research Agent',
    description: 'Retrieves relevant supporting knowledge.'
  },
  {
    name: 'Script Writer Agent',
    description: 'Creates conversational podcast scripts.'
  },
  {
    name: 'Fact Checker Agent',
    description: 'Reviews script accuracy and supporting evidence.'
  },
  {
    name: 'Voice Agent',
    description: 'Converts approved scripts into audio.'
  },
  {
    name: 'Video Agent',
    description: 'Produces video from existing podcast audio.'
  }
]

export default function Settings() {
  const [health, setHealth] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [updatedAt, setUpdatedAt] = useState(null)
  const [refreshKey, setRefreshKey] = useState(0)

  useEffect(() => {
    let active = true

    async function checkHealth() {
      setLoading(true)
      setError('')

      try {
        const result = await getHealth()

        if (active) {
          setHealth(result)
          setUpdatedAt(new Date())
        }

      } catch {
        if (active) {
          setHealth(null)
          setError('Unable to connect to the backend.')
        }
      } finally {
        if (active) setLoading(false)
      }
    }

    checkHealth()

    return () => { active = false }

  }, [refreshKey])

  return (
    <div className="mx-auto max-w-6xl space-y-8">

      <div className="flex flex-wrap items-center
        justify-between gap-4">

        <div>
          <div className="mb-3 flex items-center gap-3">

            <SettingsIcon
              size={36}
              className="text-violet-400"
            />

            <h1 className="text-3xl font-bold">
              Settings
            </h1>

          </div>

          <p className="text-zinc-400">
            Manage your intelligent content workspace.
          </p>
        </div>

        <button
          type="button"
          disabled={loading}
          onClick={() => setRefreshKey(key => key + 1)}
          className="inline-flex items-center gap-2
            rounded-xl border border-zinc-700
            bg-zinc-900 px-4 py-3 text-sm
            hover:border-violet-500"
        >
          <RefreshCw
            size={18}
            className={loading ? 'animate-spin' : ''}
          />
          Refresh Status
        </button>

      </div>

      <Section
        title="System Health"
        description="Live status of core backend services."
        icon={Activity}
      >

        {error && (
          <div role="alert" className="mb-4 flex
            items-center gap-3 rounded-xl
            border border-red-900 bg-red-500/5
            p-4 text-sm text-red-400">

            <AlertTriangle size={20}/>
            {error}

          </div>
        )}

        <HealthRow
          label="Backend API"
          icon={Server}
          status={loading
            ? undefined
            : health
              ? health.status === 'healthy'
              : false}
        />

        <HealthRow
          label="SQLite Database"
          icon={Database}
          status={loading || health?.database === undefined
            ? undefined
            : health.database === 'connected'}
        />

        <HealthRow
          label="Generation Worker"
          icon={Cpu}
          status={loading
            ? undefined
            : health?.worker_running}
        />

        <DetailRow
          label="Processing Jobs"
          value={health?.processing_jobs ?? 'Unknown'}
        />

        <DetailRow
          label="Queued Jobs"
          value={health?.queued_jobs ?? 'Unknown'}
        />

        {updatedAt && (
          <p className="mt-5 text-xs text-zinc-500">
            Last successful check:
            {' '}{updatedAt.toLocaleString()}
          </p>
        )}

      </Section>

      <div className="grid gap-6 xl:grid-cols-2">

        <Section
          title="AI Engine"
          description="Configured project architecture."
          icon={Brain}
        >

          <DetailRow
            label="Language Models"
            value="Gemini / Ollama"
          />

          <DetailRow
            label="Workflow Orchestration"
            value="n8n"
          />

          <DetailRow
            label="Knowledge Retrieval"
            value="RAG"
          />

          <DetailRow
            label="Vector Database"
            value="Qdrant"
          />

          <DetailRow
            label="Embedding Model"
            value="Nomic Embed Text"
          />

          <DetailRow
            label="Voice Engine"
            value="Kokoro TTS"
          />

          <DetailRow
            label="Video Processing"
            value="FFmpeg"
          />

          <p className="mt-5 text-xs text-zinc-500">
            Architecture information only.
            Individual engine availability is not checked here.
          </p>

        </Section>

        <Section
          title="Storage & Configuration"
          description="Current project configuration."
          icon={HardDrive}
        >

          <DetailRow
            label="Primary Database"
            value="SQLite"
          />

          <DetailRow
            label="Media Storage"
            value="Local Database"
          />

          <DetailRow
            label="Supported Documents"
            value="PDF, DOCX, TXT, PPTX"
          />

          <DetailRow
            label="Upload Limit"
            value="10 MB"
          />

          <DetailRow
            label="Podcast Duration"
            value="1–30 minutes"
          />

          <DetailRow
            label="Audio Format"
            value="MP3"
          />

          <DetailRow
            label="Video Format"
            value="MP4"
          />

          <DetailRow
            label="Browser localStorage"
            value="Not Used"
          />

        </Section>

      </div>

      <Section
        title="Multi-Agent Architecture"
        description="Specialized agents responsible for content generation."
        icon={Workflow}
      >

        <div className="grid gap-4 sm:grid-cols-2">

          {agents.map((agent, index) => (

            <div
              key={agent.name}
              className="flex items-start gap-4
                rounded-xl border border-zinc-800
                bg-zinc-950 p-4"
            >

              <div className="flex h-10 w-10
                shrink-0 items-center justify-center
                rounded-xl bg-violet-500/10
                font-semibold text-violet-400">

                {String(index + 1).padStart(2, '0')}

              </div>

              <div>

                <h3 className="text-sm font-semibold">
                  {agent.name}
                </h3>

                <p className="mt-2 text-xs leading-relaxed
                  text-zinc-400">
                  {agent.description}
                </p>

              </div>

            </div>

          ))}

        </div>

      </Section>

      <Section
        title="Language Support"
        description="Content languages."
        icon={Languages}
      >

        <div className="grid gap-3 sm:grid-cols-2
          lg:grid-cols-3">

          {languages.map(language => (

            <div
              key={language}
              className="flex items-center justify-between
                gap-3 rounded-xl border border-zinc-800
                bg-zinc-950 p-4"
            >

              <span className="text-sm">{language}</span>

              <span className={`text-xs ${
                language === 'English'
                  ? 'text-emerald-400'
                  : 'text-zinc-500'
              }`}>

                {language === 'English'
                  ? 'Supported'
                  : ''}

              </span>

            </div>

          ))}

        </div>

        <div className="mt-5 flex items-start gap-3
          rounded-xl bg-blue-500/5 p-4">

          <Info
            size={20}
            className="shrink-0 text-blue-400"
          />

          <p className="text-sm text-zinc-400">
            All content is generated in English.
</p>

        </div>

      </Section>

      <Section
        title="Privacy & Security"
        description="Existing protection mechanisms."
        icon={ShieldCheck}
      >

        {[
          {
            title: 'Sensitive Information Filtering',
            description:
              'Detects supported patterns of sensitive information before generation.'
          },
          {
            title: 'Script Fact-Checking',
            description:
              'Reviews generated scripts against supporting document evidence.'
          },
          {
            title: 'Script Approval',
            description:
              'Requires an approved script before the protected voice generation stage.'
          },
          {
            title: 'Local Media Storage',
            description:
              'Generated media is stored through the local SQLite backend.'
          }
        ].map(item => (

          <div
            key={item.title}
            className="flex items-start gap-4
              border-b border-zinc-800 py-5 last:border-0"
          >

            <CheckCircle
              size={22}
              className="mt-1 shrink-0 text-emerald-400"
            />

            <div>

              <h3 className="font-medium">
                {item.title}
              </h3>

              <p className="mt-2 text-sm text-zinc-400">
                {item.description}
              </p>

            </div>

          </div>

        ))}

        <div className="mt-5 flex items-start gap-3
          rounded-xl border border-amber-900
          bg-amber-500/5 p-4">

          <AlertTriangle
            size={20}
            className="shrink-0 text-amber-400"
          />

          <p className="text-sm text-zinc-400">
            Cloud AI processing may transmit sanitized
            content to an external model provider.
            Sensitive information filtering does not
            guarantee detection of all personal data.
          </p>

        </div>

      </Section>

      <section className={`${panel} py-10 text-center`}>

        <AudioWaveform
          size={60}
          className="mx-auto mb-5 text-violet-400"
        />

        <h2 className="text-2xl font-bold">
          PodcastCraft AI
        </h2>

        <p className="mt-3 text-zinc-400">
          Multi-Agent Content Platform
        </p>

        <p className="mt-2 text-sm text-zinc-500">
          Version 1.0 · Development
        </p>

        <div className="mt-6 flex flex-wrap
          justify-center gap-3">

          {[
            'Podcast Studio',
            'Smart Classroom',
            'Enterprise Studio'
          ].map(studio => (

            <span
              key={studio}
              className="rounded-full border
                border-zinc-700 px-4 py-2
                text-xs text-zinc-400"
            >
              {studio}
            </span>

          ))}

        </div>

      </section>

    </div>
  )
}
