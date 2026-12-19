import { BrowserRouter, Route, Routes, Link } from 'react-router-dom'
import { Authenticator } from '@aws-amplify/ui-react'
import Home from './pages/Home.jsx'
import RecipePage from './pages/RecipePage.jsx'
import CookPage from './pages/CookPage.jsx'
import SharedPage from './pages/SharedPage.jsx'
import Header from './components/Header.jsx'

function Protected({ children }) {
  return (
    <Authenticator
      signUpAttributes={['email']}
      components={{
        Header: () => (
          <div className="pb-4 pt-10 text-center">
            <h1 className="text-4xl font-bold text-masala">Andaaz Se</h1>
            <p className="text-masala-soft">Dadi ka andaaz, ab recipe mein</p>
          </div>
        ),
      }}
    >
      {({ signOut, user }) => (
        <>
          <Header user={user} signOut={signOut} />
          {children}
        </>
      )}
    </Authenticator>
  )
}

export default function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/" element={<Protected><Home /></Protected>} />
        <Route path="/r/:id" element={<Protected><RecipePage /></Protected>} />
        <Route path="/r/:id/cook" element={<Protected><CookPage /></Protected>} />
        <Route path="/s/:token" element={<><Header /><SharedPage /></>} />
        <Route path="/s/:token/cook" element={<CookPage shared />} />
        <Route path="*" element={<div className="p-10 text-center">Page nahi mila. <Link className="underline" to="/">Ghar chalo</Link></div>} />
      </Routes>
    </BrowserRouter>
  )
}
