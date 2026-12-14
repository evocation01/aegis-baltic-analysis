import { describe, it, expect, vi } from "vitest"
import { render, screen } from "@testing-library/react"
import HomePage from "./page"

describe("HomePage", () => {
  it("renders the heading", () => {
    render(<HomePage />)
    expect(screen.getByText("Aegis Baltic Analysis")).toBeInTheDocument()
  })

  it("renders unknown device when navigator is not available", () => {
    vi.stubGlobal("navigator", undefined)
    try {
      render(<HomePage />)
      expect(screen.getByText("unknown")).toBeInTheDocument()
    } finally {
      vi.unstubAllGlobals()
    }
  })
})
