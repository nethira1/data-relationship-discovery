import './globals.css'
import React from 'react'

export const metadata = {
  title: 'Data Relationship Discovery Copilot',
  description: 'Enterprise-grade metadata extraction, relationship discovery, and predictive analytics engine.',
}

export default function RootLayout({
  children,
}: {
  children: React.ReactNode
}) {
  return (
    <html lang="en" className="dark">
      <body className="bg-background text-foreground antialiased min-h-screen flex flex-col font-sans">
        {children}
      </body>
    </html>
  )
}
