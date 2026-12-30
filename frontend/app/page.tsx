import Link from 'next/link'

const FEATURES = [
  { title: 'Analytics', body: 'Visualize your listening habits with interactive charts and graphs.' },
  { title: 'Music DNA', body: 'Five scores for discovery, loyalty, diversity, consistency and exploration, each with its formula.' },
  { title: 'Privacy', body: 'Files go only to the SoNora backend you run. The app makes no calls to third-party analytics.' },
]

export default function Home() {
  return (
    <div className="flex min-h-screen flex-col items-center justify-center p-8">
      <h1 className="mb-6 text-center text-4xl font-bold md:text-6xl">SoNora</h1>
      <p className="mb-12 max-w-2xl text-center text-lg md:text-xl">
        Upload a Spotify or Last.fm export, see your listening patterns, and compare profiles.
      </p>
      <div className="grid w-full max-w-4xl grid-cols-1 gap-8 md:grid-cols-3">
        {FEATURES.map((f) => (
          <div key={f.title} className="rounded-lg bg-gray-100 p-6 dark:bg-gray-800">
            <h3 className="mb-2 text-xl font-semibold">{f.title}</h3>
            <p className="text-gray-600 dark:text-gray-400">{f.body}</p>
          </div>
        ))}
      </div>
      <div className="mt-12">
        <Link href="/dashboard" className="rounded-lg bg-indigo-600 px-8 py-3 text-white transition-colors hover:bg-indigo-700">
          Get Started
        </Link>
      </div>
    </div>
  )
}
