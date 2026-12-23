import { NavLink } from 'react-router-dom'
import {
  AudioWaveform,
  LayoutDashboard,
  Mic,
  Headphones,
  Video,
  GraduationCap,
  Building2,
  Library,
  Activity,
  Settings,
  X
} from 'lucide-react'

const groups = [
  {
    title: 'WORKSPACE',
    items: [
      ['Dashboard', '/', LayoutDashboard],
      ['Podcast Studio', '/create', Mic],
      ['Audio Studio', '/audio', Headphones],
      ['Video Studio', '/video', Video]
    ]
  },
  {
    title: 'LEARNING & TRAINING',
    items: [
      ['Smart Classroom', '/classroom', GraduationCap],
      ['Enterprise Studio', '/enterprise', Building2]
    ]
  },
  {
    title: 'MANAGEMENT',
    items: [
      ['Media Library', '/library', Library],
      ['Activity', '/activity', Activity],
      ['Settings', '/settings', Settings]
    ]
  }
]

export default function Sidebar({ open, onClose }) {
  return (
    <>
      {open && (
        <button
          aria-label="Close navigation"
          className="fixed inset-0 z-40 bg-black/60 lg:hidden"
          onClick={onClose}
        />
      )}

      <aside className={`
        fixed inset-y-0 left-0 z-50 w-64
        flex flex-col bg-[#111113]
        border-r border-zinc-800
        transition-transform duration-300
        ${open ? 'translate-x-0' : '-translate-x-full'}
        lg:translate-x-0
      `}>

        <div className="flex h-20 items-center gap-3 px-5">
          <AudioWaveform
            size={30}
            className="shrink-0 text-violet-400"
          />

          <div className="flex-1">
            <h1 className="font-semibold">
              PodcastCraft AI
            </h1>
            <p className="text-xs text-zinc-500">
              Intelligent Content Studio
            </p>
          </div>

          <button
            onClick={onClose}
            aria-label="Close sidebar"
            className="lg:hidden"
          >
            <X size={20}/>
          </button>
        </div>

        <nav className="flex-1 overflow-y-auto px-3 py-4">
          {groups.map(group => (
            <div key={group.title} className="mb-7">
              <p className="mb-3 px-3 text-[10px]
                font-semibold tracking-widest text-zinc-500">
                {group.title}
              </p>

              <div className="space-y-1">
                {group.items.map(([name, path, Icon]) => (
                  <NavLink
                    key={path}
                    to={path}
                    end={path === '/'}
                    onClick={onClose}
                    className={({ isActive }) => `
                      flex items-center gap-3 rounded-xl
                      px-3 py-3 text-sm transition-colors
                      ${isActive
                        ? 'bg-violet-500/15 text-violet-400'
                        : 'text-zinc-400 hover:bg-zinc-800 hover:text-white'}
                    `}
                  >
                    <Icon size={19}/>
                    {name}
                  </NavLink>
                ))}
              </div>
            </div>
          ))}
        </nav>

        <div className="border-t border-zinc-800 p-5">
          <p className="text-xs text-zinc-500">
            PodcastCraft AI
          </p>
          <p className="mt-1 text-xs text-zinc-600">
            Multi-Agent Content Platform
          </p>
        </div>

      </aside>
    </>
  )
}
