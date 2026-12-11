import type { Metadata } from "next"
import "./globals.css"

export const metadata: Metadata = {
  title: "Aegis Baltic Analysis",
  description: "Data science and intelligence application",
}

export default function RootLayout({
  children,
}: {
  children: React.ReactNode
}): JSX.Element {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  )
}
