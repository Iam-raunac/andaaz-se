import { Link } from 'react-router-dom'

export default function Header({ user, signOut }) {
  return (
    <header className="sticky top-0 z-20 border-b border-masala/10 bg-cream/90 backdrop-blur">
      <div className="mx-auto flex max-w-6xl items-center justify-between px-4 py-3">
        <Link to="/" className="flex items-center gap-2">
          <img src="/favicon.svg" alt="" className="h-8 w-8" />
          <span className="font-display text-2xl font-bold leading-none">Andaaz Se</span>
        </Link>
        {user && (
          <div className="flex items-center gap-3 text-sm">
            <span className="hidden text-masala-soft sm:inline">{user.signInDetails?.loginId}</span>
            <button className="btn-ghost py-1 text-sm" onClick={signOut}>Logout</button>
          </div>
        )}
      </div>
    </header>
  )
}
