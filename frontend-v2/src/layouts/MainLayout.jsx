import { useState } from 'react'
import { Outlet } from 'react-router-dom'
import { Menu } from 'lucide-react'
import Sidebar from '../components/Sidebar'

export default function MainLayout() {
  const [sidebarOpen, setSidebarOpen] = useState(false)

  return (
    <div className="min-h-screen bg-[#09090b]">

      <Sidebar
        open={sidebarOpen}
        onClose={() => setSidebarOpen(false)}
      />

      <div className="lg:ml-64 min-h-screen">

        <header className="sticky top-0 z-30 flex h-16
          items-center gap-4 border-b border-zinc-800
          bg-[#09090b]/95 px-4 backdrop-blur md:px-8">

          <button
            aria-label="Open navigation"
            className="lg:hidden"
            onClick={() => setSidebarOpen(true)}
          >
            <Menu size={24}/>
          </button>

          <div>
            <p className="text-sm font-medium">
              AI Content Workspace
            </p>
            <p className="text-xs text-zinc-500">
              Create. Learn. Train.
            </p>
          </div>

        </header>

        <main className="mx-auto w-full max-w-[1600px]
          p-4 md:p-8">
          <Outlet/>
        </main>

      </div>
    </div>
  )
}
