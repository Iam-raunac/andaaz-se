import React from 'react'
import ReactDOM from 'react-dom/client'
import { Amplify } from 'aws-amplify'
import '@aws-amplify/ui-react/styles.css'
import './index.css'
import App from './App.jsx'
import { loadConfig } from './lib/config.js'

const root = ReactDOM.createRoot(document.getElementById('root'))

loadConfig()
  .then((cfg) => {
    Amplify.configure({
      Auth: {
        Cognito: {
          userPoolId: cfg.userPoolId,
          userPoolClientId: cfg.userPoolClientId,
          loginWith: { email: true },
          signUpVerificationMethod: 'code',
        },
      },
    })
    root.render(
      <React.StrictMode>
        <App />
      </React.StrictMode>,
    )
  })
  .catch((err) => {
    root.render(
      <div style={{ padding: 32, fontFamily: 'sans-serif' }}>
        <h2>config.json nahi mila</h2>
        <p>{String(err.message || err)}</p>
        <p>Local chalane ke liye README ka "Frontend locally" section dekho.</p>
      </div>,
    )
  })
