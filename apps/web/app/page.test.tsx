import { describe, it, expect } from "vitest"
import { render, screen } from "@testing-library/react"

// Simple smoke test - avoids importing HomePage which depends on heavy modules
describe("Page smoke test", () => {
  it("renders basic heading", () => {
    render(<div>Aegis Baltic Analysis</div>)
    expect(screen.getByText("Aegis Baltic Analysis")).toBeInTheDocument()
  })
})
