import { useEffect, useMemo, useState } from 'react'
import './App.css'

function App() {
  const [text, setText] = useState('')
  const [referenceAudio, setReferenceAudio] = useState(null)
  const [audioUrl, setAudioUrl] = useState('')
  const [isLoading, setIsLoading] = useState(false)
  const [error, setError] = useState('')

  const apiBaseUrl = useMemo(
    () => (import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000').replace(/\/$/, ''),
    [],
  )

  useEffect(() => {
    return () => {
      if (audioUrl) {
        URL.revokeObjectURL(audioUrl)
      }
    }
  }, [audioUrl])

  const handleSubmit = async (event) => {
    event.preventDefault()

    if (!text.trim()) {
      setError('Please enter text for voice cloning.')
      return
    }

    if (!referenceAudio) {
      setError('Please upload a reference audio file (.wav preferred).')
      return
    }

    setError('')
    setIsLoading(true)

    const formData = new FormData()
    formData.append('text', text.trim())
    formData.append('reference_audio', referenceAudio)

    try {
      const response = await fetch(`${apiBaseUrl}/clone`, {
        method: 'POST',
        body: formData,
      })

      if (!response.ok) {
        const contentType = response.headers.get('content-type') || ''
        let message = `Request failed with status ${response.status}.`

        if (contentType.includes('application/json')) {
          const data = await response.json()
          if (data?.detail || data?.error || data?.message) {
            message = data.detail || data.error || data.message
          }
        }

        throw new Error(message)
      }

      const blob = await response.blob()
      if (audioUrl) {
        URL.revokeObjectURL(audioUrl)
      }

      const nextAudioUrl = URL.createObjectURL(blob)
      setAudioUrl(nextAudioUrl)
    } catch (requestError) {
      if (requestError instanceof TypeError) {
        setError(`Cannot connect to ${apiBaseUrl}/clone. Start the backend API server and try again.`)
      } else {
        setError(requestError.message || 'Unable to clone voice right now.')
      }
    } finally {
      setIsLoading(false)
    }
  }

  return (
    <main className="relative min-h-screen overflow-hidden bg-slate-950 px-4 py-10 text-slate-100">
      <div className="pointer-events-none absolute inset-0 bg-[radial-gradient(circle_at_top,rgba(244,114,182,0.23),transparent_40%),radial-gradient(circle_at_80%_10%,rgba(34,211,238,0.20),transparent_36%),radial-gradient(circle_at_50%_80%,rgba(251,191,36,0.12),transparent_28%)]" />

      <section className="relative mx-auto w-full max-w-3xl rounded-3xl border border-white/15 bg-white/5 p-6 backdrop-blur-xl md:p-10">
        <p className="text-sm uppercase tracking-[0.25em] text-cyan-300/90">XTTS v2 Interface</p>
        <h1 className="mt-3 text-3xl font-semibold leading-tight md:text-5xl">
          Clone a voice from one sample and generate fresh speech.
        </h1>
        <p className="mt-4 max-w-2xl text-sm text-slate-300 md:text-base">
          Upload a clean reference clip, type what you want spoken, then submit to generate cloned audio.
        </p>

        <form onSubmit={handleSubmit} className="mt-8 space-y-6">
          <div>
            <label htmlFor="text" className="mb-2 block text-sm font-medium text-slate-200">
              Text to synthesize
            </label>
            <textarea
              id="text"
              value={text}
              onChange={(event) => setText(event.target.value)}
              rows={5}
              placeholder="Type the sentence you want the cloned voice to speak..."
              className="w-full rounded-2xl border border-white/20 bg-slate-900/80 px-4 py-3 text-slate-100 outline-none transition focus:border-cyan-300 focus:ring-2 focus:ring-cyan-300/30"
            />
          </div>

          <div>
            <label htmlFor="reference-audio" className="mb-2 block text-sm font-medium text-slate-200">
              Reference audio file
            </label>
            <input
              id="reference-audio"
              type="file"
              accept="audio/*,.wav"
              onChange={(event) => setReferenceAudio(event.target.files?.[0] || null)}
              className="block w-full rounded-2xl border border-dashed border-white/30 bg-slate-900/70 px-4 py-3 text-sm text-slate-200 file:mr-4 file:rounded-xl file:border-0 file:bg-cyan-300 file:px-4 file:py-2 file:font-medium file:text-slate-950 hover:border-cyan-300/60"
            />
            <p className="mt-2 text-xs text-slate-400">
              Best quality: 6-20 seconds, minimal background noise, single speaker.
            </p>
          </div>

          {error && (
            <p className="rounded-xl border border-rose-300/40 bg-rose-400/10 px-3 py-2 text-sm text-rose-200">{error}</p>
          )}

          <button
            type="submit"
            disabled={isLoading}
            className="inline-flex w-full items-center justify-center rounded-2xl bg-cyan-300 px-5 py-3 font-semibold text-slate-950 transition hover:bg-cyan-200 disabled:cursor-not-allowed disabled:bg-cyan-300/60"
          >
            {isLoading ? 'Generating cloned voice...' : 'Clone Voice'}
          </button>
        </form>

        <div className="mt-8 space-y-4 rounded-2xl border border-white/15 bg-slate-900/65 p-5">
          <h2 className="text-lg font-semibold">Cloned Voice Output</h2>
          {audioUrl ? (
            <>
              <audio controls src={audioUrl} className="w-full" />
              <a
                href={audioUrl}
                download="cloned-output.wav"
                className="inline-block rounded-xl border border-cyan-300/50 px-4 py-2 text-sm text-cyan-200 transition hover:bg-cyan-300/10"
              >
                Download output audio
              </a>
            </>
          ) : (
            <p className="text-sm text-slate-400">Generated audio will appear here after a successful request.</p>
          )}
        </div>

        <p className="mt-6 text-xs text-slate-400">
          API endpoint: {apiBaseUrl}/clone
        </p>
      </section>
    </main>
  )
}

export default App
