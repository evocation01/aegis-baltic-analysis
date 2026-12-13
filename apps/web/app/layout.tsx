import type { Metadata } from "next"
import "./globals.css"
import type { ReactElement } from "react"

export const metadata: Metadata = {
  title: "Aegis Baltic Analysis",
  description: "Data science and intelligence application",
}

export default function RootLayout({
  children,
}: {
  children: React.ReactNode
}): ReactElement {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  )
}
